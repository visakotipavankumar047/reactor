pub mod fuel;
pub mod pubchem;
pub mod science;

use std::sync::OnceLock;
use std::time::Duration;

use pyo3::exceptions::{PyRuntimeError, PyTimeoutError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList};
use tokio::runtime::Runtime;

use crate::fuel::{
    analyze_fuel_blend as rust_analyze_fuel_blend, BlendComponentInput, BlendStatus, FuelBlendResult,
    FuelError, REFERENCE_FUELS,
};
use crate::pubchem::{Compound, PubChemClient, PubChemError};
use crate::science::{
    BalanceStatus, MassBalanceResult, MassFlowUnit, PressureUnit, ScienceError, Stream,
    TemperatureUnit, DEFAULT_MASS_TOLERANCE,
};

struct HttpState {
    runtime: Runtime,
    client: PubChemClient,
}

static HTTP_STATE: OnceLock<Result<HttpState, String>> = OnceLock::new();

fn http_state() -> PyResult<&'static HttpState> {
    let init = HTTP_STATE.get_or_init(|| {
        let runtime = tokio::runtime::Builder::new_current_thread()
            .enable_all()
            .build()
            .map_err(|err| format!("failed to initialize async runtime: {err}"))?;
        let client = PubChemClient::new().map_err(|err| err.to_string())?;
        Ok(HttpState { runtime, client })
    });

    init.as_ref()
        .map_err(|msg| PyRuntimeError::new_err(msg.clone()))
}

fn pubchem_err_to_py(err: PubChemError) -> PyErr {
    match err {
        PubChemError::EmptyQuery
        | PubChemError::Deserialize(_)
        | PubChemError::InvalidField { .. } => PyValueError::new_err(err.to_string()),
        PubChemError::Timeout => PyTimeoutError::new_err(err.to_string()),
        PubChemError::RateLimited
        | PubChemError::Http(_)
        | PubChemError::UnexpectedStatus { .. } => PyRuntimeError::new_err(err.to_string()),
    }
}

fn science_err_to_py(err: ScienceError) -> PyErr {
    PyValueError::new_err(err.to_string())
}

fn fuel_err_to_py(err: FuelError) -> PyErr {
    PyValueError::new_err(err.to_string())
}

fn fuel_result_to_py<'py>(py: Python<'py>, res: FuelBlendResult) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    let status = match res.status {
        BlendStatus::Supported => "supported",
        BlendStatus::PartialUnsupportedFuelData => "partial_unsupported_fuel_data",
    };
    d.set_item("status", status)?;
    d.set_item("total_mass_kg", res.total_mass_kg)?;
    d.set_item("ideal_mix_temp_k", res.ideal_mix_temp_k)?;
    d.set_item("ideal_volume_liters", res.ideal_volume_liters)?;
    d.set_item("ideal_density_kg_m3", res.ideal_density_kg_m3)?;
    d.set_item("blend_lhv_mj_kg", res.blend_lhv_mj_kg)?;
    d.set_item("total_energy_mj", res.total_energy_mj)?;
    d.set_item("energy_density_mj_l", res.energy_density_mj_l)?;
    d.set_item("stoich_o2_kg_per_kg", res.stoich_o2_kg_per_kg)?;
    d.set_item("stoich_air_fuel_ratio", res.stoich_air_fuel_ratio)?;
    d.set_item("unsupported_formulas", res.unsupported_formulas)?;
    d.set_item("warnings", res.warnings)?;

    let comps = PyList::empty(py);
    for c in res.components {
        let cd = PyDict::new(py);
        cd.set_item("formula", c.formula)?;
        cd.set_item("name", c.name)?;
        cd.set_item("mass_kg", c.mass_kg)?;
        cd.set_item("mass_fraction", c.mass_fraction)?;
        cd.set_item("volume_liters", c.volume_liters)?;
        cd.set_item("lhv_contribution_mj", c.lhv_contribution_mj)?;
        cd.set_item("reference_known", c.reference_known)?;
        comps.append(cd)?;
    }
    d.set_item("components", comps)?;
    Ok(d)
}

fn compound_to_py<'py>(py: Python<'py>, c: Compound) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    d.set_item("cid", c.cid)?;
    d.set_item("title", c.title)?;
    d.set_item("molecular_formula", c.molecular_formula)?;
    d.set_item("molecular_weight", c.molecular_weight)?;
    d.set_item("smiles", c.smiles)?;
    d.set_item("iupac_name", c.iupac_name)?;
    d.set_item("source", c.source)?;
    Ok(d)
}

fn balance_to_py<'py>(py: Python<'py>, res: MassBalanceResult) -> PyResult<Bound<'py, PyDict>> {
    let d = PyDict::new(py);
    let status = match res.status {
        BalanceStatus::Converged => "converged",
        BalanceStatus::ResidualExceeded => "residual_exceeded",
    };
    d.set_item("component_names", res.component_names)?;
    d.set_item("outlet_flows_kg_s", res.outlet_flows_kg_s)?;
    d.set_item("mass_fractions", res.mass_fractions)?;
    d.set_item("total_inlet_kg_s", res.total_inlet_kg_s)?;
    d.set_item("total_outlet_kg_s", res.total_outlet_kg_s)?;
    d.set_item("residual_kg_s", res.residual_kg_s)?;
    d.set_item("tolerance_kg_s", res.tolerance_kg_s)?;
    d.set_item("status", status)?;
    Ok(d)
}

fn parse_temperature_unit(s: &str) -> PyResult<TemperatureUnit> {
    match s {
        "K" => Ok(TemperatureUnit::Kelvin),
        "C" => Ok(TemperatureUnit::Celsius),
        "F" => Ok(TemperatureUnit::Fahrenheit),
        _ => Err(PyValueError::new_err(format!(
            "unsupported temperature unit: {s:?} (expected K, C, or F)"
        ))),
    }
}

fn parse_mass_flow_unit(s: &str) -> PyResult<MassFlowUnit> {
    match s {
        "kg/s" => Ok(MassFlowUnit::KgPerSec),
        "g/s" => Ok(MassFlowUnit::GPerSec),
        "kg/h" => Ok(MassFlowUnit::KgPerHour),
        "lb/h" => Ok(MassFlowUnit::LbPerHour),
        _ => Err(PyValueError::new_err(format!(
            "unsupported mass_flow unit: {s:?} (expected kg/s, g/s, kg/h, or lb/h)"
        ))),
    }
}

fn parse_pressure_unit(s: &str) -> PyResult<PressureUnit> {
    match s {
        "Pa" => Ok(PressureUnit::Pascal),
        "kPa" => Ok(PressureUnit::Kilopascal),
        "bar" => Ok(PressureUnit::Bar),
        "atm" => Ok(PressureUnit::Atmosphere),
        _ => Err(PyValueError::new_err(format!(
            "unsupported pressure unit: {s:?} (expected Pa, kPa, bar, or atm)"
        ))),
    }
}

fn extract_stream(dict: &Bound<'_, PyDict>, index: usize) -> PyResult<Stream> {
    let flows: Vec<f64> = dict
        .get_item("flows")?
        .ok_or_else(|| PyValueError::new_err(format!("inlet[{index}] missing key 'flows'")))?
        .extract()?;
    let temperature_k: f64 = dict
        .get_item("temperature_k")?
        .ok_or_else(|| {
            PyValueError::new_err(format!("inlet[{index}] missing key 'temperature_k'"))
        })?
        .extract()?;
    let pressure_pa: f64 = dict
        .get_item("pressure_pa")?
        .ok_or_else(|| PyValueError::new_err(format!("inlet[{index}] missing key 'pressure_pa'")))?
        .extract()?;

    Stream::new(flows, temperature_k, pressure_pa).map_err(science_err_to_py)
}

#[pymodule]
mod reactor {
    use super::*;

    /// Formats the sum of two numbers as string.
    #[pyfunction]
    fn sum_as_string(a: usize, b: usize) -> PyResult<String> {
        Ok((a + b).to_string())
    }

    /// Converts a physical quantity between supported units via SI base units.
    #[pyfunction]
    fn convert_unit(kind: &str, value: f64, from_unit: &str, to_unit: &str) -> PyResult<f64> {
        match kind {
            "temperature" => science::convert(
                value,
                parse_temperature_unit(from_unit)?,
                parse_temperature_unit(to_unit)?,
            ),
            "mass_flow" => science::convert(
                value,
                parse_mass_flow_unit(from_unit)?,
                parse_mass_flow_unit(to_unit)?,
            ),
            "pressure" => science::convert(
                value,
                parse_pressure_unit(from_unit)?,
                parse_pressure_unit(to_unit)?,
            ),
            _ => {
                return Err(PyValueError::new_err(format!(
                    "unsupported unit kind: {kind:?} (expected temperature, mass_flow, or pressure)"
                )))
            }
        }
        .map_err(science_err_to_py)
    }

    /// Computes mass fractions (`None` when total flow is zero).
    #[pyfunction]
    fn mass_fractions(flows_kg_s: Vec<f64>) -> PyResult<Option<Vec<f64>>> {
        science::mass_fractions(&flows_kg_s).map_err(science_err_to_py)
    }

    /// Solves a steady-state, nonreactive mass balance across inlet streams.
    #[pyfunction]
    #[pyo3(signature = (component_names, inlets, tolerance_kg_s = DEFAULT_MASS_TOLERANCE))]
    fn mix_streams<'py>(
        py: Python<'py>,
        component_names: Vec<String>,
        inlets: &Bound<'py, PyList>,
        tolerance_kg_s: f64,
    ) -> PyResult<Bound<'py, PyDict>> {
        let mut parsed_inlets = Vec::with_capacity(inlets.len());
        for (idx, item) in inlets.iter().enumerate() {
            let dict = item.cast::<PyDict>().map_err(|_| {
                PyValueError::new_err(format!("inlet[{idx}] must be a dict"))
            })?;
            parsed_inlets.push(extract_stream(dict, idx)?);
        }

        // Release the GIL while running pure-Rust calculation on owned data.
        let result = py
            .detach(move || {
                let name_refs: Vec<&str> = component_names.iter().map(String::as_str).collect();
                science::mix_streams(&name_refs, &parsed_inlets, tolerance_kg_s)
            })
            .map_err(science_err_to_py)?;

        balance_to_py(py, result)
    }

    /// Parses a PubChem PUG REST JSON payload into a compound dict (or `None` if not found).
    #[pyfunction]
    fn parse_compound_json<'py>(
        py: Python<'py>,
        json_str: &str,
    ) -> PyResult<Option<Bound<'py, PyDict>>> {
        let parsed = pubchem::parse_compound_response(json_str).map_err(pubchem_err_to_py)?;
        parsed.map(|c| compound_to_py(py, c)).transpose()
    }

    /// Queries PubChem by compound name with shared rate limiting and GIL released during I/O.
    #[pyfunction]
    #[pyo3(signature = (name, timeout_secs = 10.0))]
    fn search_compound<'py>(
        py: Python<'py>,
        name: String,
        timeout_secs: f64,
    ) -> PyResult<Option<Bound<'py, PyDict>>> {
        if name.trim().is_empty() {
            return Err(pubchem_err_to_py(PubChemError::EmptyQuery));
        }
        if !timeout_secs.is_finite() || timeout_secs <= 0.0 {
            return Err(PyValueError::new_err(
                "timeout_secs must be finite and > 0",
            ));
        }

        let state = http_state()?;
        let timeout = Duration::from_secs_f64(timeout_secs);

        // Detach from the GIL so other Python threads stay responsive during HTTP I/O.
        let result = py
            .detach(move || {
                state.runtime.block_on(async {
                    tokio::time::timeout(timeout, state.client.search_by_name(&name))
                        .await
                        .map_err(|_| PubChemError::Timeout)?
                })
            })
            .map_err(pubchem_err_to_py)?;

        result.map(|c| compound_to_py(py, c)).transpose()
    }

    /// Searches PubChem by molecular formula (e.g. `C2H6O`) returning matching compounds.
    #[pyfunction]
    #[pyo3(signature = (formula, max_records = 15, timeout_secs = 15.0))]
    fn search_by_formula<'py>(
        py: Python<'py>,
        formula: String,
        max_records: usize,
        timeout_secs: f64,
    ) -> PyResult<Vec<Bound<'py, PyDict>>> {
        if formula.trim().is_empty() {
            return Err(pubchem_err_to_py(PubChemError::EmptyQuery));
        }
        if !timeout_secs.is_finite() || timeout_secs <= 0.0 {
            return Err(PyValueError::new_err(
                "timeout_secs must be finite and > 0",
            ));
        }
        let state = http_state()?;
        let timeout = Duration::from_secs_f64(timeout_secs);
        let compounds = py
            .detach(move || {
                state.runtime.block_on(async {
                    tokio::time::timeout(timeout, state.client.search_by_formula(&formula, max_records))
                        .await
                        .map_err(|_| PubChemError::Timeout)?
                })
            })
            .map_err(pubchem_err_to_py)?;

        compounds.into_iter().map(|c| compound_to_py(py, c)).collect()
    }

    /// Fetches up to 100 compounds from PubChem in one batch request.
    #[pyfunction]
    #[pyo3(signature = (cids, timeout_secs = 15.0))]
    fn fetch_compounds_by_cids<'py>(
        py: Python<'py>,
        cids: Vec<u64>,
        timeout_secs: f64,
    ) -> PyResult<Vec<Bound<'py, PyDict>>> {
        if !timeout_secs.is_finite() || timeout_secs <= 0.0 {
            return Err(PyValueError::new_err(
                "timeout_secs must be finite and > 0",
            ));
        }
        let state = http_state()?;
        let timeout = Duration::from_secs_f64(timeout_secs);
        let compounds = py
            .detach(move || {
                state.runtime.block_on(async {
                    tokio::time::timeout(timeout, state.client.fetch_by_cids(&cids))
                        .await
                        .map_err(|_| PubChemError::Timeout)?
                })
            })
            .map_err(pubchem_err_to_py)?;

        compounds.into_iter().map(|c| compound_to_py(py, c)).collect()
    }

    /// Returns live compound-name suggestions from PubChem autocomplete.
    #[pyfunction]
    #[pyo3(signature = (query, limit = 12, timeout_secs = 10.0))]
    fn suggest_compound_names(
        py: Python<'_>,
        query: String,
        limit: usize,
        timeout_secs: f64,
    ) -> PyResult<Vec<String>> {
        if query.trim().is_empty() {
            return Err(pubchem_err_to_py(PubChemError::EmptyQuery));
        }
        if !timeout_secs.is_finite() || timeout_secs <= 0.0 {
            return Err(PyValueError::new_err(
                "timeout_secs must be finite and > 0",
            ));
        }
        let state = http_state()?;
        let timeout = Duration::from_secs_f64(timeout_secs);
        py.detach(move || {
            state.runtime.block_on(async {
                tokio::time::timeout(timeout, state.client.suggest_names(&query, limit))
                    .await
                    .map_err(|_| PubChemError::Timeout)?
            })
        })
        .map_err(pubchem_err_to_py)
    }

    /// Returns documented handbook reference fuels supported for energy & stoichiometry blends.
    #[pyfunction]
    fn list_reference_fuels<'py>(py: Python<'py>) -> PyResult<Vec<Bound<'py, PyDict>>> {
        REFERENCE_FUELS
            .iter()
            .map(|f| {
                let d = PyDict::new(py);
                d.set_item("formula", f.formula)?;
                d.set_item("name", f.name)?;
                d.set_item("molar_mass_g_mol", f.molar_mass_g_mol)?;
                d.set_item("density_kg_m3", f.density_kg_m3)?;
                d.set_item("lhv_mj_kg", f.lhv_mj_kg)?;
                d.set_item("stoich_o2_kg_per_kg", f.stoich_o2_kg_per_kg)?;
                d.set_item("reference_note", f.reference_note)?;
                Ok(d)
            })
            .collect()
    }

    /// Analyzes nonreactive formula mixing, ideal blend energy (LHV), and stoichiometric AFR in Rust.
    #[pyfunction]
    fn analyze_fuel_blend<'py>(
        py: Python<'py>,
        components: &Bound<'py, PyList>,
    ) -> PyResult<Bound<'py, PyDict>> {
        let mut parsed = Vec::with_capacity(components.len());
        for (idx, item) in components.iter().enumerate() {
            let dict = item
                .cast::<PyDict>()
                .map_err(|_| PyValueError::new_err(format!("component[{idx}] must be a dict")))?;
            let formula: String = dict
                .get_item("formula")?
                .ok_or_else(|| PyValueError::new_err(format!("component[{idx}] missing 'formula'")))?
                .extract()?;
            let mass_kg: f64 = dict
                .get_item("mass_kg")?
                .ok_or_else(|| PyValueError::new_err(format!("component[{idx}] missing 'mass_kg'")))?
                .extract()?;
            let temperature_k: f64 = dict
                .get_item("temperature_k")?
                .ok_or_else(|| {
                    PyValueError::new_err(format!("component[{idx}] missing 'temperature_k'"))
                })?
                .extract()?;
            parsed.push(BlendComponentInput {
                formula,
                mass_kg,
                temperature_k,
            });
        }

        let res = py
            .detach(move || rust_analyze_fuel_blend(&parsed))
            .map_err(fuel_err_to_py)?;
        fuel_result_to_py(py, res)
    }
}
