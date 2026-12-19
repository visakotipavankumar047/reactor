use std::fmt;

use crate::science::{
    neumaier_sum, validate_finite, validate_with, ScienceError, TemperatureUnit, UnitConvert,
};

// Dry air O2 mass fraction (~23.2% O2 by mass, NIST/standard engineering handbooks).
const AIR_O2_MASS_FRACTION: f64 = 0.232;

/// Documented reference properties for curated fuels and inert diluents (liquid/reference state).
/// Values are standard engineering handbook / NIST Chemistry WebBook reference constants.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct ReferenceFuel {
    pub formula: &'static str,
    pub name: &'static str,
    pub molar_mass_g_mol: f64,
    pub density_kg_m3: f64,
    pub lhv_mj_kg: f64,
    /// Stoichiometric O2 mass required per kg of fuel for complete oxidation (kg O2 / kg fuel).
    pub stoich_o2_kg_per_kg: f64,
    pub reference_note: &'static str,
}

pub const REFERENCE_FUELS: &[ReferenceFuel] = &[
    ReferenceFuel {
        formula: "CH4O",
        name: "Methanol",
        molar_mass_g_mol: 32.04,
        density_kg_m3: 792.0,
        lhv_mj_kg: 19.9,
        stoich_o2_kg_per_kg: 1.498,
        reference_note: "Liquid @ 298 K (NIST/handbook LHV)",
    },
    ReferenceFuel {
        formula: "C2H6O",
        name: "Ethanol",
        molar_mass_g_mol: 46.07,
        density_kg_m3: 789.0,
        lhv_mj_kg: 26.8,
        stoich_o2_kg_per_kg: 2.084,
        reference_note: "Liquid @ 298 K (NIST/handbook LHV)",
    },
    ReferenceFuel {
        formula: "C3H8O",
        name: "Isopropanol",
        molar_mass_g_mol: 60.10,
        density_kg_m3: 786.0,
        lhv_mj_kg: 30.4,
        stoich_o2_kg_per_kg: 2.396,
        reference_note: "Liquid @ 298 K (handbook LHV)",
    },
    ReferenceFuel {
        formula: "C3H6O",
        name: "Acetone (solvent/oxygenate)",
        molar_mass_g_mol: 58.08,
        density_kg_m3: 784.0,
        lhv_mj_kg: 28.5,
        stoich_o2_kg_per_kg: 2.204,
        reference_note: "Liquid @ 298 K (handbook LHV)",
    },
    ReferenceFuel {
        formula: "C7H16",
        name: "n-Heptane",
        molar_mass_g_mol: 100.21,
        density_kg_m3: 684.0,
        lhv_mj_kg: 44.6,
        stoich_o2_kg_per_kg: 3.513,
        reference_note: "Liquid @ 298 K (primary reference fuel)",
    },
    ReferenceFuel {
        formula: "C8H18",
        name: "Iso-octane",
        molar_mass_g_mol: 114.23,
        density_kg_m3: 692.0,
        lhv_mj_kg: 44.3,
        stoich_o2_kg_per_kg: 3.502,
        reference_note: "Liquid @ 298 K (RON 100 reference fuel)",
    },
    ReferenceFuel {
        formula: "C3H8",
        name: "Propane (liquefied ref.)",
        molar_mass_g_mol: 44.10,
        density_kg_m3: 493.0,
        lhv_mj_kg: 46.4,
        stoich_o2_kg_per_kg: 3.628,
        reference_note: "Sat. liquid @ 298 K (handbook LHV)",
    },
    ReferenceFuel {
        formula: "CH4",
        name: "Methane (LNG ref.)",
        molar_mass_g_mol: 16.04,
        density_kg_m3: 422.0,
        lhv_mj_kg: 50.0,
        stoich_o2_kg_per_kg: 3.990,
        reference_note: "Cryo liquid ref. for density; gas LHV 50.0 MJ/kg",
    },
    ReferenceFuel {
        formula: "H2",
        name: "Hydrogen (LH2 ref.)",
        molar_mass_g_mol: 2.016,
        density_kg_m3: 70.8,
        lhv_mj_kg: 120.0,
        stoich_o2_kg_per_kg: 7.937,
        reference_note: "Cryo LH2 @ 20 K density; gas LHV 120.0 MJ/kg",
    },
    ReferenceFuel {
        formula: "H2O",
        name: "Water (inert diluent)",
        molar_mass_g_mol: 18.015,
        density_kg_m3: 997.0,
        lhv_mj_kg: 0.0,
        stoich_o2_kg_per_kg: 0.0,
        reference_note: "Non-combustible liquid @ 298 K",
    },
];

pub fn lookup_reference_fuel(formula: &str) -> Option<&'static ReferenceFuel> {
    let key = formula.trim();
    REFERENCE_FUELS
        .iter()
        .find(|f| f.formula.eq_ignore_ascii_case(key))
}

#[derive(Debug, Clone)]
pub struct BlendComponentInput {
    pub formula: String,
    pub mass_kg: f64,
    pub temperature_k: f64,
}

#[derive(Debug, Clone)]
pub struct ComponentContribution {
    pub formula: String,
    pub name: String,
    pub mass_kg: f64,
    pub mass_fraction: f64,
    pub volume_liters: Option<f64>,
    pub lhv_contribution_mj: Option<f64>,
    pub reference_known: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BlendStatus {
    Supported,
    PartialUnsupportedFuelData,
}

#[derive(Debug, Clone)]
pub struct FuelBlendResult {
    pub status: BlendStatus,
    pub total_mass_kg: f64,
    /// Ideal equal-Cp temperature estimate (K).
    pub ideal_mix_temp_k: Option<f64>,
    /// Ideal volume-additive total volume (L) and mixture density (kg/m3), only when all components have reference density.
    pub ideal_volume_liters: Option<f64>,
    pub ideal_density_kg_m3: Option<f64>,
    /// Mass-weighted blend Lower Heating Value (MJ/kg) and total chemical energy content (MJ).
    pub blend_lhv_mj_kg: Option<f64>,
    pub total_energy_mj: Option<f64>,
    pub energy_density_mj_l: Option<f64>,
    pub stoich_o2_kg_per_kg: Option<f64>,
    pub stoich_air_fuel_ratio: Option<f64>,
    pub components: Vec<ComponentContribution>,
    pub unsupported_formulas: Vec<String>,
    pub warnings: Vec<String>,
}

#[derive(Debug, Clone, PartialEq)]
pub enum FuelError {
    Science(ScienceError),
}

impl fmt::Display for FuelError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Science(err) => write!(f, "{err}"),
        }
    }
}

impl std::error::Error for FuelError {}

impl From<ScienceError> for FuelError {
    fn from(err: ScienceError) -> Self {
        Self::Science(err)
    }
}

/// Evaluates ideal nonreactive mixing + documented fuel blend energy & stoichiometry.
///
/// Unknown formulas are never assigned fabricated heating values or densities;
/// instead energy/stoichiometry fields return `None` and `unsupported_formulas` lists them.
pub fn analyze_fuel_blend(inputs: &[BlendComponentInput]) -> Result<FuelBlendResult, FuelError> {
    if inputs.is_empty() {
        return Err(ScienceError::EmptyInput("components").into());
    }

    for item in inputs {
        if item.formula.trim().is_empty() {
            return Err(ScienceError::EmptyInput("formula").into());
        }
        validate_with("mass_kg", item.mass_kg, |m| m >= 0.0, "must be >= 0.0")?;
        TemperatureUnit::validate_si(item.temperature_k)?;
    }

    let total_mass_kg = neumaier_sum(inputs.iter().map(|c| c.mass_kg));
    let ideal_mix_temp_k = if total_mass_kg > 0.0 {
        let weighted = neumaier_sum(inputs.iter().map(|c| c.mass_kg * c.temperature_k));
        Some(validate_finite("ideal_mix_temp_k", weighted / total_mass_kg)?)
    } else {
        None
    };

    let mut unsupported_formulas = Vec::new();
    let mut components = Vec::with_capacity(inputs.len());
    let mut vol_liters_terms = Vec::with_capacity(inputs.len());
    let mut energy_mj_terms = Vec::with_capacity(inputs.len());
    let mut o2_kg_terms = Vec::with_capacity(inputs.len());
    let mut all_known = true;

    for item in inputs {
        let mass_fraction = if total_mass_kg > 0.0 {
            item.mass_kg / total_mass_kg
        } else {
            0.0
        };
        if let Some(ref_fuel) = lookup_reference_fuel(&item.formula) {
            // 1 kg / (kg/m3) = m3 -> * 1000 = liters
            let vol_l = (item.mass_kg / ref_fuel.density_kg_m3) * 1000.0;
            let e_mj = item.mass_kg * ref_fuel.lhv_mj_kg;
            let o2_kg = item.mass_kg * ref_fuel.stoich_o2_kg_per_kg;
            vol_liters_terms.push(vol_l);
            energy_mj_terms.push(e_mj);
            o2_kg_terms.push(o2_kg);
            components.push(ComponentContribution {
                formula: ref_fuel.formula.to_string(),
                name: ref_fuel.name.to_string(),
                mass_kg: item.mass_kg,
                mass_fraction,
                volume_liters: Some(vol_l),
                lhv_contribution_mj: Some(e_mj),
                reference_known: true,
            });
        } else {
            all_known = false;
            unsupported_formulas.push(item.formula.trim().to_string());
            components.push(ComponentContribution {
                formula: item.formula.trim().to_string(),
                name: "Unknown (no fuel reference)".to_string(),
                mass_kg: item.mass_kg,
                mass_fraction,
                volume_liters: None,
                lhv_contribution_mj: None,
                reference_known: false,
            });
        }
    }

    let mut warnings = vec![
        "Ideal nonreactive mixing + handbook LHV model only; does not account for excess volume, azeotropes, flash point, or reaction kinetics.".to_string(),
        "Not operational safety approval; verify compatibility and SDS before physical mixing.".to_string(),
    ];

    if !all_known {
        warnings.push(format!(
            "No curated fuel reference data for: {}. Energy/density fields withheld instead of fabricated.",
            unsupported_formulas.join(", ")
        ));
    }

    if total_mass_kg == 0.0 || !all_known {
        return Ok(FuelBlendResult {
            status: if all_known {
                BlendStatus::Supported
            } else {
                BlendStatus::PartialUnsupportedFuelData
            },
            total_mass_kg,
            ideal_mix_temp_k,
            ideal_volume_liters: None,
            ideal_density_kg_m3: None,
            blend_lhv_mj_kg: None,
            total_energy_mj: None,
            energy_density_mj_l: None,
            stoich_o2_kg_per_kg: None,
            stoich_air_fuel_ratio: None,
            components,
            unsupported_formulas,
            warnings,
        });
    }

    let total_vol_l = neumaier_sum(vol_liters_terms.into_iter());
    let total_energy_mj = neumaier_sum(energy_mj_terms.into_iter());
    let total_o2_kg = neumaier_sum(o2_kg_terms.into_iter());

    let ideal_density_kg_m3 = if total_vol_l > 0.0 {
        Some((total_mass_kg / total_vol_l) * 1000.0)
    } else {
        None
    };
    let blend_lhv_mj_kg = Some(total_energy_mj / total_mass_kg);
    let energy_density_mj_l = if total_vol_l > 0.0 {
        Some(total_energy_mj / total_vol_l)
    } else {
        None
    };
    let stoich_o2_kg_per_kg = Some(total_o2_kg / total_mass_kg);
    let stoich_air_fuel_ratio = Some((total_o2_kg / total_mass_kg) / AIR_O2_MASS_FRACTION);

    Ok(FuelBlendResult {
        status: BlendStatus::Supported,
        total_mass_kg,
        ideal_mix_temp_k,
        ideal_volume_liters: Some(total_vol_l),
        ideal_density_kg_m3,
        blend_lhv_mj_kg,
        total_energy_mj: Some(total_energy_mj),
        energy_density_mj_l,
        stoich_o2_kg_per_kg,
        stoich_air_fuel_ratio,
        components,
        unsupported_formulas,
        warnings,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn assert_close(a: f64, b: f64, tol: f64) {
        assert!((a - b).abs() <= tol, "expected {b}, got {a}");
    }

    #[test]
    fn blends_ethanol_and_isooctane_analytically() {
        let res = analyze_fuel_blend(&[
            BlendComponentInput {
                formula: "C2H6O".into(),
                mass_kg: 0.5,
                temperature_k: 298.15,
            },
            BlendComponentInput {
                formula: "C8H18".into(),
                mass_kg: 0.5,
                temperature_k: 318.15,
            },
        ])
        .unwrap();

        assert_eq!(res.status, BlendStatus::Supported);
        assert_close(res.total_mass_kg, 1.0, 1e-12);
        assert_close(res.ideal_mix_temp_k.unwrap(), 308.15, 1e-9);
        // 0.5 * 26.8 + 0.5 * 44.3 = 35.55 MJ/kg
        assert_close(res.blend_lhv_mj_kg.unwrap(), 35.55, 1e-9);
        assert_close(res.total_energy_mj.unwrap(), 35.55, 1e-9);
        assert!(res.ideal_volume_liters.unwrap() > 1.0);
        assert!(res.stoich_air_fuel_ratio.unwrap() > 10.0);
    }

    #[test]
    fn water_dilution_cuts_fuel_lhv_proportionally() {
        let res = analyze_fuel_blend(&[
            BlendComponentInput {
                formula: "CH4O".into(),
                mass_kg: 1.0,
                temperature_k: 298.15,
            },
            BlendComponentInput {
                formula: "H2O".into(),
                mass_kg: 1.0,
                temperature_k: 298.15,
            },
        ])
        .unwrap();

        assert_close(res.blend_lhv_mj_kg.unwrap(), 19.9 * 0.5, 1e-9);
    }

    #[test]
    fn methane_stoich_air_fuel_ratio_matches_handbook() {
        let res = analyze_fuel_blend(&[BlendComponentInput {
            formula: "CH4".into(),
            mass_kg: 1.0,
            temperature_k: 298.15,
        }])
        .unwrap();

        // ~3.99 / 0.232 ≈ 17.20 kg air / kg CH4
        assert_close(res.stoich_air_fuel_ratio.unwrap(), 3.990 / 0.232, 1e-6);
    }

    #[test]
    fn unknown_formula_never_fabricates_fuel_energy() {
        let res = analyze_fuel_blend(&[BlendComponentInput {
            formula: "C99H200O5".into(),
            mass_kg: 1.0,
            temperature_k: 298.15,
        }])
        .unwrap();

        assert_eq!(res.status, BlendStatus::PartialUnsupportedFuelData);
        assert_eq!(res.blend_lhv_mj_kg, None);
        assert_eq!(res.stoich_air_fuel_ratio, None);
        assert_eq!(res.unsupported_formulas, vec!["C99H200O5"]);
    }

    #[test]
    fn rejects_invalid_inputs() {
        assert!(analyze_fuel_blend(&[]).is_err());
        assert!(analyze_fuel_blend(&[BlendComponentInput {
            formula: "CH4".into(),
            mass_kg: -1.0,
            temperature_k: 298.15,
        }])
        .is_err());
    }
}
