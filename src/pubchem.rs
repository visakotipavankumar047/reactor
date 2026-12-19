use std::fmt;
use std::sync::Arc;
use std::time::Duration;

use reqwest::StatusCode;
use serde::{Deserialize, Serialize};
use tokio::sync::Mutex;
use tokio::time::Instant;

const DEFAULT_BASE_URL: &str = "https://pubchem.ncbi.nlm.nih.gov/rest/pug";
const DEFAULT_AUTOCOMPLETE_URL: &str = "https://pubchem.ncbi.nlm.nih.gov/rest/autocomplete";
const DEFAULT_TIMEOUT: Duration = Duration::from_secs(10);
// PubChem PUG REST policy allows up to 5 requests/second (200 ms spacing).
const DEFAULT_MIN_INTERVAL: Duration = Duration::from_millis(200);
const PROPERTIES: &str = "Title,MolecularFormula,MolecularWeight,ConnectivitySMILES,IUPACName";
const SOURCE_LABEL: &str = "PubChem PUG REST";
const MAX_BATCH_CIDS: usize = 100;

/// Normalized compound reference record retrieved from PubChem.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Compound {
    pub cid: u64,
    pub title: Option<String>,
    pub molecular_formula: Option<String>,
    pub molecular_weight: Option<f64>,
    pub smiles: Option<String>,
    pub iupac_name: Option<String>,
    pub source: String,
}

#[derive(Debug, Deserialize)]
struct PropertyResponse {
    #[serde(rename = "PropertyTable")]
    property_table: PropertyTable,
}

#[derive(Debug, Deserialize)]
struct PropertyTable {
    #[serde(rename = "Properties")]
    properties: Vec<RawCompound>,
}

#[derive(Debug, Deserialize)]
struct RawCompound {
    #[serde(rename = "CID")]
    cid: u64,
    #[serde(rename = "Title")]
    title: Option<String>,
    #[serde(rename = "MolecularFormula")]
    molecular_formula: Option<String>,
    // PubChem returns MolecularWeight as a JSON string (e.g. "46.07"), not a number.
    #[serde(rename = "MolecularWeight")]
    molecular_weight: Option<String>,
    #[serde(rename = "ConnectivitySMILES", alias = "CanonicalSMILES")]
    connectivity_smiles: Option<String>,
    #[serde(rename = "IUPACName")]
    iupac_name: Option<String>,
}

#[derive(Debug, Deserialize)]
struct FaultResponse {
    #[serde(rename = "Fault")]
    fault: Fault,
}

#[derive(Debug, Deserialize)]
struct Fault {
    #[serde(rename = "Code")]
    code: String,
    #[serde(rename = "Message")]
    message: String,
}

#[derive(Debug, Deserialize)]
struct IdentifierResponse {
    #[serde(rename = "IdentifierList")]
    identifier_list: IdentifierList,
}

#[derive(Debug, Deserialize)]
struct IdentifierList {
    #[serde(rename = "CID")]
    cids: Vec<u64>,
}

#[derive(Debug, Deserialize)]
struct AutocompleteResponse {
    dictionary_terms: Option<DictionaryTerms>,
}

#[derive(Debug, Deserialize)]
struct DictionaryTerms {
    compound: Option<Vec<String>>,
}

/// Errors produced by `PubChemClient` requests and response parsing.
#[derive(Debug)]
pub enum PubChemError {
    EmptyQuery,
    Http(reqwest::Error),
    Timeout,
    RateLimited,
    UnexpectedStatus { status: u16, body: String },
    Deserialize(serde_json::Error),
    InvalidField { field: &'static str, value: String },
}

impl fmt::Display for PubChemError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::EmptyQuery => write!(f, "compound name query must not be empty"),
            Self::Http(err) => write!(f, "HTTP request failed: {err}"),
            Self::Timeout => write!(f, "PubChem request timed out"),
            Self::RateLimited => write!(f, "PubChem rate limit exceeded or server busy"),
            Self::UnexpectedStatus { status, body } => {
                write!(f, "PubChem returned HTTP {status}: {body}")
            }
            Self::Deserialize(err) => write!(f, "failed to parse PubChem JSON: {err}"),
            Self::InvalidField { field, value } => {
                write!(f, "invalid numeric value for {field}: {value:?}")
            }
        }
    }
}

impl std::error::Error for PubChemError {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            Self::Http(err) => Some(err),
            Self::Deserialize(err) => Some(err),
            _ => None,
        }
    }
}

impl From<reqwest::Error> for PubChemError {
    fn from(err: reqwest::Error) -> Self {
        if err.is_timeout() {
            Self::Timeout
        } else {
            Self::Http(err)
        }
    }
}

impl From<serde_json::Error> for PubChemError {
    fn from(err: serde_json::Error) -> Self {
        Self::Deserialize(err)
    }
}

/// Async client for PubChem PUG REST with request timeout and shared rate limiting.
#[derive(Clone)]
pub struct PubChemClient {
    http: reqwest::Client,
    base_url: String,
    autocomplete_url: String,
    min_interval: Duration,
    // Shared across clones so concurrent callers respect one global request pace.
    next_request_at: Arc<Mutex<Option<Instant>>>,
}

impl PubChemClient {
    pub fn new() -> Result<Self, PubChemError> {
        Self::with_config(DEFAULT_TIMEOUT, DEFAULT_MIN_INTERVAL)
    }

    pub fn with_config(timeout: Duration, min_interval: Duration) -> Result<Self, PubChemError> {
        Self::build(DEFAULT_BASE_URL.to_string(), timeout, min_interval)
    }

    fn build(
        base_url: String,
        timeout: Duration,
        min_interval: Duration,
    ) -> Result<Self, PubChemError> {
        let http = reqwest::Client::builder()
            .timeout(timeout)
            .user_agent("reactor/0.1.0")
            .build()?;

        Ok(Self {
            http,
            base_url,
            autocomplete_url: DEFAULT_AUTOCOMPLETE_URL.to_string(),
            min_interval,
            next_request_at: Arc::new(Mutex::new(None)),
        })
    }

    async fn get_text(&self, url: String) -> Result<(StatusCode, String), PubChemError> {
        self.wait_for_slot().await;
        let response = self.http.get(url).send().await?;
        let status = response.status();
        let body = response.text().await?;
        Ok((status, body))
    }

    /// Searches PubChem by compound name.
    ///
    /// Returns `Ok(None)` when PubChem reports no matching compound (HTTP 404).
    pub async fn search_by_name(&self, name: &str) -> Result<Option<Compound>, PubChemError> {
        let trimmed = name.trim();
        if trimmed.is_empty() {
            return Err(PubChemError::EmptyQuery);
        }

        let encoded = encode_path_segment(trimmed);
        let url = format!(
            "{}/compound/name/{encoded}/property/{PROPERTIES}/JSON",
            self.base_url.trim_end_matches('/')
        );

        let (status, body) = self.get_text(url).await?;

        match status {
            StatusCode::OK => parse_compound_response(&body),
            StatusCode::NOT_FOUND => Ok(None),
            StatusCode::TOO_MANY_REQUESTS | StatusCode::SERVICE_UNAVAILABLE => {
                Err(PubChemError::RateLimited)
            }
            _ => Err(PubChemError::UnexpectedStatus {
                status: status.as_u16(),
                body,
            }),
        }
    }

    /// Fetches properties for up to `MAX_BATCH_CIDS` CIDs in a single HTTP request.
    pub async fn fetch_by_cids(&self, cids: &[u64]) -> Result<Vec<Compound>, PubChemError> {
        if cids.is_empty() {
            return Ok(Vec::new());
        }
        let capped: Vec<String> = cids
            .iter()
            .take(MAX_BATCH_CIDS)
            .map(u64::to_string)
            .collect();
        let url = format!(
            "{}/compound/cid/{}/property/{PROPERTIES}/JSON",
            self.base_url.trim_end_matches('/'),
            capped.join(",")
        );

        let (status, body) = self.get_text(url).await?;
        match status {
            StatusCode::OK => parse_compounds_response(&body),
            StatusCode::NOT_FOUND => Ok(Vec::new()),
            StatusCode::TOO_MANY_REQUESTS | StatusCode::SERVICE_UNAVAILABLE => {
                Err(PubChemError::RateLimited)
            }
            _ => Err(PubChemError::UnexpectedStatus {
                status: status.as_u16(),
                body,
            }),
        }
    }

    /// Searches PubChem by molecular formula (e.g. `C2H6O`, `H2O`, `C6H6`).
    pub async fn search_by_formula(
        &self,
        formula: &str,
        max_records: usize,
    ) -> Result<Vec<Compound>, PubChemError> {
        let trimmed = formula.trim();
        if trimmed.is_empty() {
            return Err(PubChemError::EmptyQuery);
        }
        let limit = max_records.clamp(1, 50);
        let encoded = encode_path_segment(trimmed);
        let cid_url = format!(
            "{}/compound/fastformula/{encoded}/cids/JSON?MaxRecords={limit}",
            self.base_url.trim_end_matches('/')
        );

        let (status, body) = self.get_text(cid_url).await?;
        let cids = match status {
            StatusCode::OK => parse_cids_response(&body)?,
            StatusCode::NOT_FOUND => return Ok(Vec::new()),
            StatusCode::TOO_MANY_REQUESTS | StatusCode::SERVICE_UNAVAILABLE => {
                return Err(PubChemError::RateLimited);
            }
            _ => {
                return Err(PubChemError::UnexpectedStatus {
                    status: status.as_u16(),
                    body,
                });
            }
        };
        self.fetch_by_cids(&cids).await
    }

    /// Returns live compound-name suggestions from PubChem autocomplete.
    pub async fn suggest_names(
        &self,
        query: &str,
        limit: usize,
    ) -> Result<Vec<String>, PubChemError> {
        let trimmed = query.trim();
        if trimmed.is_empty() {
            return Err(PubChemError::EmptyQuery);
        }
        let capped = limit.clamp(1, 25);
        let encoded = encode_path_segment(trimmed);
        let url = format!(
            "{}/compound/{encoded}/json?limit={capped}",
            self.autocomplete_url.trim_end_matches('/')
        );

        let (status, body) = self.get_text(url).await?;
        match status {
            StatusCode::OK => parse_autocomplete_response(&body),
            StatusCode::NOT_FOUND => Ok(Vec::new()),
            StatusCode::TOO_MANY_REQUESTS | StatusCode::SERVICE_UNAVAILABLE => {
                Err(PubChemError::RateLimited)
            }
            _ => Err(PubChemError::UnexpectedStatus {
                status: status.as_u16(),
                body,
            }),
        }
    }

    async fn wait_for_slot(&self) {
        if self.min_interval.is_zero() {
            return;
        }

        // Reserve the next timestamp and drop the lock before sleeping so tasks queue fairly.
        let wait_until = {
            let mut next = self.next_request_at.lock().await;
            let now = Instant::now();
            let scheduled = match *next {
                Some(slot) if slot > now => slot,
                _ => now,
            };
            *next = Some(scheduled + self.min_interval);
            scheduled
        };

        tokio::time::sleep_until(wait_until).await;
    }
}

/// Parses a PubChem property JSON payload (or `PUGREST.NotFound` fault) into a single `Compound`.
pub fn parse_compound_response(json: &str) -> Result<Option<Compound>, PubChemError> {
    Ok(parse_compounds_response(json)?.into_iter().next())
}

/// Parses a PubChem property JSON payload containing one or more compounds.
pub fn parse_compounds_response(json: &str) -> Result<Vec<Compound>, PubChemError> {
    if let Ok(fault_resp) = serde_json::from_str::<FaultResponse>(json) {
        if fault_resp.fault.code == "PUGREST.NotFound" {
            return Ok(Vec::new());
        }
        return Err(PubChemError::UnexpectedStatus {
            status: 0,
            body: format!("{}: {}", fault_resp.fault.code, fault_resp.fault.message),
        });
    }

    let parsed: PropertyResponse = serde_json::from_str(json)?;
    parsed
        .property_table
        .properties
        .into_iter()
        .map(|raw| {
            let molecular_weight = parse_optional_f64("MolecularWeight", raw.molecular_weight)?;
            Ok(Compound {
                cid: raw.cid,
                title: raw.title,
                molecular_formula: raw.molecular_formula,
                molecular_weight,
                smiles: raw.connectivity_smiles,
                iupac_name: raw.iupac_name,
                source: SOURCE_LABEL.to_string(),
            })
        })
        .collect()
}

/// Parses PubChem `IdentifierList.CID` JSON response.
pub fn parse_cids_response(json: &str) -> Result<Vec<u64>, PubChemError> {
    if let Ok(fault_resp) = serde_json::from_str::<FaultResponse>(json) {
        if fault_resp.fault.code == "PUGREST.NotFound" {
            return Ok(Vec::new());
        }
        return Err(PubChemError::UnexpectedStatus {
            status: 0,
            body: format!("{}: {}", fault_resp.fault.code, fault_resp.fault.message),
        });
    }
    let parsed: IdentifierResponse = serde_json::from_str(json)?;
    Ok(parsed.identifier_list.cids)
}

/// Parses PubChem autocomplete `dictionary_terms.compound` JSON response.
pub fn parse_autocomplete_response(json: &str) -> Result<Vec<String>, PubChemError> {
    let parsed: AutocompleteResponse = serde_json::from_str(json)?;
    Ok(parsed
        .dictionary_terms
        .and_then(|t| t.compound)
        .unwrap_or_default())
}

fn parse_optional_f64(
    field: &'static str,
    raw: Option<String>,
) -> Result<Option<f64>, PubChemError> {
    let Some(text) = raw else {
        return Ok(None);
    };
    let value: f64 = text.trim().parse().map_err(|_| PubChemError::InvalidField {
        field,
        value: text.clone(),
    })?;
    if !value.is_finite() {
        return Err(PubChemError::InvalidField { field, value: text });
    }
    Ok(Some(value))
}

fn encode_path_segment(input: &str) -> String {
    let mut out = String::with_capacity(input.len());
    for byte in input.bytes() {
        if byte.is_ascii_alphanumeric() || matches!(byte, b'-' | b'_' | b'.' | b'~') {
            out.push(byte as char);
        } else {
            out.push('%');
            out.push(hex_digit(byte >> 4));
            out.push(hex_digit(byte & 0x0f));
        }
    }
    out
}

fn hex_digit(nibble: u8) -> char {
    match nibble {
        0..=9 => (b'0' + nibble) as char,
        10..=15 => (b'A' + (nibble - 10)) as char,
        _ => unreachable!("nibble is always 0..=15"),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    use tokio::net::TcpListener;

    const ETHANOL_FIXTURE: &str = include_str!("../tests/fixtures/pubchem_ethanol.json");
    const NOT_FOUND_FIXTURE: &str = include_str!("../tests/fixtures/pubchem_not_found.json");

    async fn spawn_mock_server(
        status_line: &'static str,
        body: &'static str,
        delay: Duration,
    ) -> (String, tokio::task::JoinHandle<String>) {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let addr = listener.local_addr().unwrap();
        let handle = tokio::spawn(async move {
            let (mut stream, _) = listener.accept().await.unwrap();
            let mut buf = [0u8; 1024];
            let n = stream.read(&mut buf).await.unwrap();
            let req = String::from_utf8_lossy(&buf[..n]).into_owned();
            if !delay.is_zero() {
                tokio::time::sleep(delay).await;
            }
            let response = format!(
                "HTTP/1.1 {status_line}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                body.len()
            );
            // Ignore write errors when testing client-side timeouts that close early.
            let _ = stream.write_all(response.as_bytes()).await;
            req
        });
        (format!("http://{addr}"), handle)
    }

    #[test]
    fn parses_real_ethanol_fixture() {
        let compound = parse_compound_response(ETHANOL_FIXTURE)
            .expect("valid ethanol fixture")
            .expect("compound should be present");

        assert_eq!(compound.cid, 702);
        assert_eq!(compound.title.as_deref(), Some("Ethanol"));
        assert_eq!(compound.molecular_formula.as_deref(), Some("C2H6O"));
        assert_eq!(compound.molecular_weight, Some(46.07));
        assert_eq!(compound.smiles.as_deref(), Some("CCO"));
        assert_eq!(compound.iupac_name.as_deref(), Some("ethanol"));
        assert_eq!(compound.source, "PubChem PUG REST");
    }

    #[test]
    fn parses_real_not_found_fault_fixture() {
        let result = parse_compound_response(NOT_FOUND_FIXTURE).expect("not found is Ok(None)");
        assert_eq!(result, None);
    }

    #[test]
    fn parses_batch_cids_and_autocomplete() {
        let cids_json = r#"{"IdentifierList":{"CID":[702,8254,962]}}"#;
        assert_eq!(parse_cids_response(cids_json).unwrap(), vec![702, 8254, 962]);

        let ac_json = r#"{"status":{"code":0},"total":2,"dictionary_terms":{"compound":["ethanol","ethane"]}}"#;
        assert_eq!(
            parse_autocomplete_response(ac_json).unwrap(),
            vec!["ethanol", "ethane"]
        );

        let batch = r#"{"PropertyTable":{"Properties":[
            {"CID":702,"MolecularFormula":"C2H6O","MolecularWeight":"46.07","ConnectivitySMILES":"CCO","Title":"Ethanol"},
            {"CID":962,"MolecularFormula":"H2O","MolecularWeight":"18.015","ConnectivitySMILES":"O","Title":"Water"}
        ]}}"#;
        let compounds = parse_compounds_response(batch).unwrap();
        assert_eq!(compounds.len(), 2);
        assert_eq!(compounds[1].molecular_formula.as_deref(), Some("H2O"));
    }

    #[test]
    fn handles_missing_optional_fields_without_fabricating_values() {
        let json = r#"{"PropertyTable":{"Properties":[{"CID":962}]}}"#;
        let compound = parse_compound_response(json).unwrap().unwrap();
        assert_eq!(compound.cid, 962);
        assert_eq!(compound.title, None);
        assert_eq!(compound.molecular_formula, None);
        assert_eq!(compound.molecular_weight, None);
        assert_eq!(compound.smiles, None);
        assert_eq!(compound.iupac_name, None);
    }

    #[test]
    fn rejects_invalid_or_non_finite_molecular_weight() {
        for bad in ["NaN", "inf", "not-a-number"] {
            let json = format!(
                r#"{{"PropertyTable":{{"Properties":[{{"CID":1,"MolecularWeight":"{bad}"}}]}}}}"#
            );
            let err = parse_compound_response(&json).unwrap_err();
            assert!(matches!(err, PubChemError::InvalidField { .. }));
        }
    }

    #[test]
    fn encodes_path_segments() {
        assert_eq!(encode_path_segment("sulfuric acid"), "sulfuric%20acid");
        assert_eq!(encode_path_segment("D-glucose"), "D-glucose");
        assert_eq!(encode_path_segment("a/b?c"), "a%2Fb%3Fc");
    }

    #[tokio::test]
    async fn search_by_name_rejects_empty_query() {
        let client = PubChemClient::new().unwrap();
        assert!(matches!(
            client.search_by_name("   ").await,
            Err(PubChemError::EmptyQuery)
        ));
    }

    #[tokio::test]
    async fn search_by_name_fetches_and_decodes_fixture() {
        let (base_url, server) =
            spawn_mock_server("200 OK", ETHANOL_FIXTURE, Duration::ZERO).await;
        let client =
            PubChemClient::build(base_url, Duration::from_secs(2), Duration::ZERO).unwrap();

        let compound = client.search_by_name("ethyl alcohol").await.unwrap().unwrap();
        let raw_req = server.await.unwrap();

        assert!(raw_req.starts_with(
            "GET /compound/name/ethyl%20alcohol/property/Title,MolecularFormula,MolecularWeight,ConnectivitySMILES,IUPACName/JSON HTTP/1.1"
        ));
        assert_eq!(compound.cid, 702);
        assert_eq!(compound.molecular_weight, Some(46.07));
    }

    #[tokio::test]
    async fn search_by_name_returns_none_on_404() {
        let (base_url, server) =
            spawn_mock_server("404 Not Found", NOT_FOUND_FIXTURE, Duration::ZERO).await;
        let client =
            PubChemClient::build(base_url, Duration::from_secs(2), Duration::ZERO).unwrap();

        let res = client.search_by_name("missing").await.unwrap();
        server.await.unwrap();
        assert_eq!(res, None);
    }

    #[tokio::test]
    async fn search_by_name_maps_429_to_rate_limited() {
        let (base_url, server) =
            spawn_mock_server("429 Too Many Requests", "", Duration::ZERO).await;
        let client =
            PubChemClient::build(base_url, Duration::from_secs(2), Duration::ZERO).unwrap();

        let err = client.search_by_name("ethanol").await.unwrap_err();
        server.await.unwrap();
        assert!(matches!(err, PubChemError::RateLimited));
    }

    #[tokio::test]
    async fn search_by_name_times_out() {
        let (base_url, server) =
            spawn_mock_server("200 OK", ETHANOL_FIXTURE, Duration::from_millis(250)).await;
        let client =
            PubChemClient::build(base_url, Duration::from_millis(50), Duration::ZERO).unwrap();

        let err = client.search_by_name("ethanol").await.unwrap_err();
        server.await.unwrap();
        assert!(matches!(err, PubChemError::Timeout));
    }

    #[tokio::test]
    async fn rate_limiter_spaces_concurrent_calls() {
        let min_interval = Duration::from_millis(60);
        let client =
            PubChemClient::build("http://127.0.0.1:0".to_string(), Duration::from_secs(1), min_interval)
                .unwrap();

        let start = Instant::now();
        let c1 = client.clone();
        let c2 = client.clone();
        let c3 = client.clone();
        let t1 = tokio::spawn(async move { c1.wait_for_slot().await });
        let t2 = tokio::spawn(async move { c2.wait_for_slot().await });
        let t3 = tokio::spawn(async move { c3.wait_for_slot().await });
        let _ = (t1.await, t2.await, t3.await);

        // 3 calls spaced by 60 ms take at least ~120 ms (allowing small timer jitter).
        assert!(start.elapsed() >= Duration::from_millis(100));
    }
}
