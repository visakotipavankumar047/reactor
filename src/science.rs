use std::collections::HashSet;
use std::fmt;

/// Default absolute tolerance (kg/s) for steady-state mass balance closure.
pub const DEFAULT_MASS_TOLERANCE: f64 = 1e-9;

// Exact SI conversion constants (NIST / BIPM definitions).
const CELSIUS_OFFSET_K: f64 = 273.15;
const PA_PER_KPA: f64 = 1_000.0;
const PA_PER_BAR: f64 = 100_000.0;
const PA_PER_ATM: f64 = 101_325.0;
const KG_PER_G: f64 = 0.001;
const SEC_PER_HOUR: f64 = 3_600.0;
const KG_PER_LB: f64 = 0.453_592_37;

/// Structured error type for unit conversion, validation, and balance calculations.
#[derive(Debug, Clone, PartialEq)]
pub enum ScienceError {
    NonFinite {
        field: &'static str,
        value: f64,
    },
    OutOfRange {
        field: &'static str,
        value: f64,
        rule: &'static str,
    },
    EmptyInput(&'static str),
    DuplicateComponent(String),
    ComponentMismatch {
        stream_index: usize,
        expected: usize,
        found: usize,
    },
}

impl fmt::Display for ScienceError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::NonFinite { field, value } => {
                write!(f, "{field} must be finite, got {value}")
            }
            Self::OutOfRange { field, value, rule } => {
                write!(f, "{field} = {value} violates rule: {rule}")
            }
            Self::EmptyInput(field) => write!(f, "{field} must not be empty"),
            Self::DuplicateComponent(name) => {
                write!(f, "duplicate component name: {name:?}")
            }
            Self::ComponentMismatch {
                stream_index,
                expected,
                found,
            } => write!(
                f,
                "inlet stream {stream_index} has {found} component flows, expected {expected}"
            ),
        }
    }
}

impl std::error::Error for ScienceError {}

/// Trait for physical unit enums that convert through a shared SI base unit.
pub trait UnitConvert: Copy {
    fn to_si(self, value: f64) -> f64;
    fn from_si(self, si_value: f64) -> f64;
    /// Physical domain rule checked in SI base units after conversion.
    fn validate_si(si_value: f64) -> Result<(), ScienceError> {
        validate_finite("value_si", si_value).map(|_| ())
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum TemperatureUnit {
    Kelvin,
    Celsius,
    Fahrenheit,
}

impl UnitConvert for TemperatureUnit {
    fn to_si(self, value: f64) -> f64 {
        match self {
            Self::Kelvin => value,
            Self::Celsius => value + CELSIUS_OFFSET_K,
            Self::Fahrenheit => (value - 32.0) * (5.0 / 9.0) + CELSIUS_OFFSET_K,
        }
    }

    fn from_si(self, si_value: f64) -> f64 {
        match self {
            Self::Kelvin => si_value,
            Self::Celsius => si_value - CELSIUS_OFFSET_K,
            Self::Fahrenheit => (si_value - CELSIUS_OFFSET_K) * (9.0 / 5.0) + 32.0,
        }
    }

    fn validate_si(si_value: f64) -> Result<(), ScienceError> {
        validate_with("temperature_k", si_value, |t| t >= 0.0, "must be >= 0 K")?;
        Ok(())
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MassFlowUnit {
    KgPerSec,
    GPerSec,
    KgPerHour,
    LbPerHour,
}

impl UnitConvert for MassFlowUnit {
    fn to_si(self, value: f64) -> f64 {
        match self {
            Self::KgPerSec => value,
            Self::GPerSec => value * KG_PER_G,
            Self::KgPerHour => value / SEC_PER_HOUR,
            Self::LbPerHour => value * KG_PER_LB / SEC_PER_HOUR,
        }
    }

    fn from_si(self, si_value: f64) -> f64 {
        match self {
            Self::KgPerSec => si_value,
            Self::GPerSec => si_value / KG_PER_G,
            Self::KgPerHour => si_value * SEC_PER_HOUR,
            Self::LbPerHour => si_value * SEC_PER_HOUR / KG_PER_LB,
        }
    }

    fn validate_si(si_value: f64) -> Result<(), ScienceError> {
        validate_with("mass_flow_kg_s", si_value, |m| m >= 0.0, "must be >= 0 kg/s")?;
        Ok(())
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PressureUnit {
    Pascal,
    Kilopascal,
    Bar,
    Atmosphere,
}

impl UnitConvert for PressureUnit {
    fn to_si(self, value: f64) -> f64 {
        match self {
            Self::Pascal => value,
            Self::Kilopascal => value * PA_PER_KPA,
            Self::Bar => value * PA_PER_BAR,
            Self::Atmosphere => value * PA_PER_ATM,
        }
    }

    fn from_si(self, si_value: f64) -> f64 {
        match self {
            Self::Pascal => si_value,
            Self::Kilopascal => si_value / PA_PER_KPA,
            Self::Bar => si_value / PA_PER_BAR,
            Self::Atmosphere => si_value / PA_PER_ATM,
        }
    }

    fn validate_si(si_value: f64) -> Result<(), ScienceError> {
        validate_with("pressure_pa", si_value, |p| p >= 0.0, "must be >= 0 Pa")?;
        Ok(())
    }
}

/// Converts `value` from unit `from` to unit `to` via the unit family's SI base unit.
pub fn convert<U: UnitConvert>(value: f64, from: U, to: U) -> Result<f64, ScienceError> {
    validate_finite("input_value", value)?;
    let si = from.to_si(value);
    U::validate_si(si)?;
    let out = to.from_si(si);
    validate_finite("converted_value", out)
}

/// A material stream expressed strictly in SI units (kg/s, K, Pa).
#[derive(Debug, Clone, PartialEq)]
pub struct Stream {
    pub component_flows_kg_s: Vec<f64>,
    pub temperature_k: f64,
    pub pressure_pa: f64,
}

impl Stream {
    pub fn new(
        component_flows_kg_s: Vec<f64>,
        temperature_k: f64,
        pressure_pa: f64,
    ) -> Result<Self, ScienceError> {
        if component_flows_kg_s.is_empty() {
            return Err(ScienceError::EmptyInput("component_flows_kg_s"));
        }
        validate_non_negative_slice("component_flows_kg_s", &component_flows_kg_s)?;
        TemperatureUnit::validate_si(temperature_k)?;
        PressureUnit::validate_si(pressure_pa)?;

        Ok(Self {
            component_flows_kg_s,
            temperature_k,
            pressure_pa,
        })
    }

    pub fn total_mass_flow_kg_s(&self) -> f64 {
        neumaier_sum(self.component_flows_kg_s.iter().copied())
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BalanceStatus {
    Converged,
    ResidualExceeded,
}

/// Output of a nonreactive steady-state mixer mass balance.
#[derive(Debug, Clone, PartialEq)]
pub struct MassBalanceResult {
    pub component_names: Vec<String>,
    pub outlet_flows_kg_s: Vec<f64>,
    /// `None` when total outlet flow is zero (composition is undefined, never fabricated).
    pub mass_fractions: Option<Vec<f64>>,
    pub total_inlet_kg_s: f64,
    pub total_outlet_kg_s: f64,
    pub residual_kg_s: f64,
    pub tolerance_kg_s: f64,
    pub status: BalanceStatus,
}

/// Validates that a number is finite (rejects `NaN`, `+inf`, `-inf`).
pub fn validate_finite(field: &'static str, value: f64) -> Result<f64, ScienceError> {
    if !value.is_finite() {
        return Err(ScienceError::NonFinite { field, value });
    }
    Ok(value)
}

/// Validates finiteness and a caller-supplied closure predicate.
pub fn validate_with(
    field: &'static str,
    value: f64,
    predicate: impl Fn(f64) -> bool,
    rule: &'static str,
) -> Result<f64, ScienceError> {
    validate_finite(field, value)?;
    if !predicate(value) {
        return Err(ScienceError::OutOfRange { field, value, rule });
    }
    Ok(value)
}

/// Validates every value in a slice is finite and non-negative.
pub fn validate_non_negative_slice(field: &'static str, values: &[f64]) -> Result<(), ScienceError> {
    values.iter().try_for_each(|&v| {
        validate_with(field, v, |x| x >= 0.0, "must be >= 0.0")?;
        Ok(())
    })
}

/// Neumaier compensated summation: improves on Kahan when `|value| > |sum|`.
pub fn neumaier_sum(values: impl Iterator<Item = f64>) -> f64 {
    let mut sum = 0.0;
    let mut compensation = 0.0;
    for value in values {
        let t = sum + value;
        if sum.abs() >= value.abs() {
            compensation += (sum - t) + value;
        } else {
            compensation += (value - t) + sum;
        }
        sum = t;
    }
    sum + compensation
}

/// Computes mass fractions `w_i = m_i / F`.
///
/// Returns `Ok(None)` when total flow `F == 0.0` because composition is undefined.
pub fn mass_fractions(flows_kg_s: &[f64]) -> Result<Option<Vec<f64>>, ScienceError> {
    if flows_kg_s.is_empty() {
        return Err(ScienceError::EmptyInput("flows_kg_s"));
    }
    validate_non_negative_slice("flows_kg_s", flows_kg_s)?;

    let total = neumaier_sum(flows_kg_s.iter().copied());
    if total == 0.0 {
        return Ok(None);
    }

    let fractions = flows_kg_s.iter().map(|&flow| flow / total).collect();
    Ok(Some(fractions))
}

/// Performs a steady-state, nonreactive mass balance over `inlets`.
pub fn mix_streams(
    component_names: &[&str],
    inlets: &[Stream],
    tolerance_kg_s: f64,
) -> Result<MassBalanceResult, ScienceError> {
    if component_names.is_empty() {
        return Err(ScienceError::EmptyInput("component_names"));
    }
    if inlets.is_empty() {
        return Err(ScienceError::EmptyInput("inlets"));
    }
    validate_with("tolerance_kg_s", tolerance_kg_s, |t| t >= 0.0, "must be >= 0.0")?;

    let mut seen = HashSet::with_capacity(component_names.len());
    for &name in component_names {
        let trimmed = name.trim();
        if trimmed.is_empty() {
            return Err(ScienceError::EmptyInput("component_name"));
        }
        if !seen.insert(trimmed) {
            return Err(ScienceError::DuplicateComponent(trimmed.to_string()));
        }
    }

    let n_comp = component_names.len();
    for (idx, stream) in inlets.iter().enumerate() {
        if stream.component_flows_kg_s.len() != n_comp {
            return Err(ScienceError::ComponentMismatch {
                stream_index: idx,
                expected: n_comp,
                found: stream.component_flows_kg_s.len(),
            });
        }
        validate_non_negative_slice("component_flows_kg_s", &stream.component_flows_kg_s)?;
        TemperatureUnit::validate_si(stream.temperature_k)?;
        PressureUnit::validate_si(stream.pressure_pa)?;
    }

    let outlet_flows_kg_s: Vec<f64> = (0..n_comp)
        .map(|i| neumaier_sum(inlets.iter().map(|s| s.component_flows_kg_s[i])))
        .collect();

    let total_inlet_kg_s = neumaier_sum(
        inlets
            .iter()
            .flat_map(|s| s.component_flows_kg_s.iter().copied()),
    );
    let total_outlet_kg_s = neumaier_sum(outlet_flows_kg_s.iter().copied());
    let residual_kg_s = total_inlet_kg_s - total_outlet_kg_s;
    let status = if residual_kg_s.abs() <= tolerance_kg_s {
        BalanceStatus::Converged
    } else {
        BalanceStatus::ResidualExceeded
    };

    let fractions = mass_fractions(&outlet_flows_kg_s)?;

    Ok(MassBalanceResult {
        component_names: component_names.iter().map(|&n| n.trim().to_string()).collect(),
        outlet_flows_kg_s,
        mass_fractions: fractions,
        total_inlet_kg_s,
        total_outlet_kg_s,
        residual_kg_s,
        tolerance_kg_s,
        status,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn assert_close(actual: f64, expected: f64, tol: f64) {
        assert!(
            (actual - expected).abs() <= tol,
            "expected {expected}, got {actual} (diff = {})",
            (actual - expected).abs()
        );
    }

    #[test]
    fn converts_temperature_against_analytical_points() {
        assert_close(
            convert(0.0, TemperatureUnit::Celsius, TemperatureUnit::Kelvin).unwrap(),
            273.15,
            1e-12,
        );
        assert_close(
            convert(100.0, TemperatureUnit::Celsius, TemperatureUnit::Fahrenheit).unwrap(),
            212.0,
            1e-12,
        );
        assert_close(
            convert(-40.0, TemperatureUnit::Celsius, TemperatureUnit::Fahrenheit).unwrap(),
            -40.0,
            1e-12,
        );
        assert!(matches!(
            convert(-274.0, TemperatureUnit::Celsius, TemperatureUnit::Kelvin),
            Err(ScienceError::OutOfRange { .. })
        ));
    }

    #[test]
    fn converts_mass_flow_and_pressure() {
        assert_close(
            convert(1.0, MassFlowUnit::KgPerSec, MassFlowUnit::KgPerHour).unwrap(),
            3600.0,
            1e-12,
        );
        assert_close(
            convert(500.0, MassFlowUnit::GPerSec, MassFlowUnit::KgPerSec).unwrap(),
            0.5,
            1e-12,
        );
        assert_close(
            convert(1.0, MassFlowUnit::LbPerHour, MassFlowUnit::KgPerHour).unwrap(),
            0.453_592_37,
            1e-12,
        );
        assert_close(
            convert(1.0, PressureUnit::Atmosphere, PressureUnit::Pascal).unwrap(),
            101_325.0,
            1e-9,
        );
        assert_close(
            convert(1.0, PressureUnit::Bar, PressureUnit::Kilopascal).unwrap(),
            100.0,
            1e-9,
        );
        assert!(matches!(
            convert(-1.0, PressureUnit::Bar, PressureUnit::Pascal),
            Err(ScienceError::OutOfRange { .. })
        ));
    }

    #[test]
    fn matches_prd_mixer_analytical_example() {
        let s1 = Stream::new(vec![1.0, 1.0], 298.15, 101_325.0).unwrap();
        let s2 = Stream::new(vec![2.0, 1.0], 310.0, 101_325.0).unwrap();

        let res = mix_streams(&["A", "B"], &[s1, s2], DEFAULT_MASS_TOLERANCE).unwrap();

        assert_eq!(res.status, BalanceStatus::Converged);
        assert_eq!(res.outlet_flows_kg_s, vec![3.0, 2.0]);
        assert_close(res.total_inlet_kg_s, 5.0, 1e-12);
        assert_close(res.total_outlet_kg_s, 5.0, 1e-12);
        assert_close(res.residual_kg_s, 0.0, 1e-12);

        let w = res.mass_fractions.expect("positive flow has fractions");
        assert_close(w[0], 0.6, 1e-12);
        assert_close(w[1], 0.4, 1e-12);
        assert_close(neumaier_sum(w.iter().copied()), 1.0, 1e-12);
    }

    #[test]
    fn mixer_is_invariant_to_inlet_order() {
        let a = Stream::new(vec![1.2, 0.3, 4.5], 300.0, 101_325.0).unwrap();
        let b = Stream::new(vec![2.8, 1.7, 0.5], 320.0, 101_325.0).unwrap();

        let r1 = mix_streams(&["A", "B", "C"], &[a.clone(), b.clone()], DEFAULT_MASS_TOLERANCE)
            .unwrap();
        let r2 = mix_streams(&["A", "B", "C"], &[b, a], DEFAULT_MASS_TOLERANCE).unwrap();

        for (x, y) in r1.outlet_flows_kg_s.iter().zip(&r2.outlet_flows_kg_s) {
            assert_close(*x, *y, 1e-12);
        }
        assert_close(r1.total_outlet_kg_s, r2.total_outlet_kg_s, 1e-12);
    }

    #[test]
    fn zero_flow_returns_undefined_composition() {
        let zero = Stream::new(vec![0.0, 0.0], 298.15, 101_325.0).unwrap();
        let res = mix_streams(&["A", "B"], &[zero], DEFAULT_MASS_TOLERANCE).unwrap();

        assert_eq!(res.status, BalanceStatus::Converged);
        assert_eq!(res.total_outlet_kg_s, 0.0);
        assert_eq!(res.mass_fractions, None);
    }

    #[test]
    fn neumaier_sum_preserves_small_terms_next_to_large_values() {
        assert_eq!(neumaier_sum([1.0e16, 1.0, -1.0e16].into_iter()), 1.0);
        assert_eq!(neumaier_sum([1.0, 1.0e100, 1.0, -1.0e100].into_iter()), 2.0);
    }

    #[test]
    fn rejects_invalid_and_non_finite_inputs() {
        assert!(matches!(
            convert(f64::NAN, TemperatureUnit::Kelvin, TemperatureUnit::Celsius),
            Err(ScienceError::NonFinite { .. })
        ));
        assert!(matches!(
            convert(f64::INFINITY, PressureUnit::Pascal, PressureUnit::Bar),
            Err(ScienceError::NonFinite { .. })
        ));
        assert!(matches!(
            Stream::new(vec![-0.1, 1.0], 300.0, 101_325.0),
            Err(ScienceError::OutOfRange { .. })
        ));
        assert!(matches!(
            Stream::new(vec![f64::NAN], 300.0, 101_325.0),
            Err(ScienceError::NonFinite { .. })
        ));
        assert!(matches!(
            mass_fractions(&[]),
            Err(ScienceError::EmptyInput("flows_kg_s"))
        ));

        let s_short = Stream::new(vec![1.0], 300.0, 101_325.0).unwrap();
        assert!(matches!(
            mix_streams(&["A", "B"], &[s_short], DEFAULT_MASS_TOLERANCE),
            Err(ScienceError::ComponentMismatch {
                stream_index: 0,
                expected: 2,
                found: 1,
            })
        ));

        let s_ok = Stream::new(vec![1.0, 1.0], 300.0, 101_325.0).unwrap();
        assert!(matches!(
            mix_streams(&["A", "A"], &[s_ok], DEFAULT_MASS_TOLERANCE),
            Err(ScienceError::DuplicateComponent(_))
        ));
    }
}
