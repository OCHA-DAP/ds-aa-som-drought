PROJECT_PREFIX = "ds-aa-som-drought"
STAGE = "dev"

# FAO SWALIM Somalia Drought Monitor (https://cdi.faoswalim.org)
SWALIM_API = "https://cdi.faoswalim.org/api"
SWALIM_WMS_CAPS = "https://spatial.faoswalim.org/geoserver/ows?service=WMS&request=GetCapabilities"
SWALIM_PRODUCTS = ["cdi", "spi3", "rainfall"]
# SWALIM publishes no district statistics for these products
SWALIM_NO_DISTRICT_STATS = {"rainfall"}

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

# IPC API (needs IPC_API_KEY in the environment) and FEWS NET Data Warehouse (public)
IPC_API = "https://api.ipcinfo.org"
IPC_COUNTRY = "SO"
IPC_FIRST_YEAR = 2017  # the API has nothing acute for 2015-2016; 2012-2014 analyses are thin
FDW_IPCPHASE_CSV = "https://fdw.fews.net/api/ipcphase.csv"
FDW_COUNTRY = "SO"
