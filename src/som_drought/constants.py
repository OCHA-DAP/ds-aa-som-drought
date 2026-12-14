PROJECT_PREFIX = "ds-aa-som-drought"
STAGE = "dev"

# FAO SWALIM Somalia Drought Monitor (https://cdi.faoswalim.org)
SWALIM_API = "https://cdi.faoswalim.org/api"
SWALIM_WMS_CAPS = "https://spatial.faoswalim.org/geoserver/ows?service=WMS&request=GetCapabilities"
SWALIM_PRODUCTS = ["cdi", "spi3"]

# FAO GIEWS ASIS country files for Somalia
FAO_ASIS_BASE = "https://www.fao.org/giews/earthobservation/asis/data/country/SOM"
FAO_ASIS_FILES = [
    "MAP_ASI/DATA/ASI_Dekad_Season1_data.csv",
    "MAP_ASI/DATA/ASI_AnnualSummary_Season1_data.csv",
    "MAP_ASI/DATA/ASI_AnnualSummary_Season2_data.csv",
    "MAP_ASI/DATA/MVHI_Dekad_Season1_data.csv",
    "MAP_ASI/DATA/Mean-VHI_AnnualSummary_Season1_data.csv",
    "MAP_ASI/DATA/Mean-VHI_AnnualSummary_Season2_data.csv",
    "MAP_NDVI_ANOMALY/DATA/vhi_adm1_dekad_data.csv",
]
