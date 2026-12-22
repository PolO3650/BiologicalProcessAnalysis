"""Response models of the API: pathways, reactions, molecules (proteins and others), genes, and ETL and health status.""" 
from typing import Annotated, Literal
from pydantic import AwareDatetime, BaseModel, Field, computed_field

# Human reactome entries' identifier (pathways and reactions), genes and molecules' ids (proteins or others), and link to export pathways and reactions' drawings.
REACTOME_ID_PATTERN = r"^R-HSA-\d+$"
MOLECULE_ID_PATTERN = r"^(CHEBI:\d+|[A-Z0-9]{6,10}(-\d+)?)$"
ENSEMBL_GENE_PATTERN = r"^ENSG\d{11}$"
REACTOME_EXPORTER = "https://reactome.org/ContentService/exporter"

# Type declarations: id of reactome entries, molecules and genes, rule to pick the first shown reaction and type of enzymes and molecules, as well as the chromosome possibilities.
ReactomeId = Annotated[str, Field(pattern=REACTOME_ID_PATTERN, examples=["R-HSA-70171"])]
MoleculeId = Annotated[str, Field(pattern=MOLECULE_ID_PATTERN, examples=["P19367"])]
GeneId = Annotated[str, Field(pattern=ENSEMBL_GENE_PATTERN, examples=["ENSG00000156515"])]
EntryRule = Literal["no_predecessor", "first_listed"]
CatalystKind = Literal["protein", "set", "complex"]
MoleculeKind = Literal["protein", "small_molecule"]
ChromosomeKind = Literal["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", 
    "11", "12", "13", "14", "15", "16", "17", "18", "19", "20", "21", "22", "X", "Y", "MT"]
RunStatus = Literal["running", "succeeded", "partial", "skipped", "failed"] # skipped added when the run is not done due to the lack of data changes.

# Main class used as a wrapper for the list of pathways' type classification.
class CategoryList(BaseModel):
    """The categories of the stored pathways, in alphabetical order."""
    items: list[str] = Field(min_length=1, examples=[["Energy metabolism", "Genetic information"]])

# Auxiliary class for pathways and reactions.
class PaperCount(BaseModel):
    """Number of papers Reactome cites for one year."""
    year: int = Field(ge=1900, examples=[2019])
    count: int = Field(ge=1, examples=[4])

# Auxiliary class for enzymes in reactions.
class CatalystGroup(BaseModel):
    """Reaction enzyme definition: protein, set (any one member can do the job) or complex (every member works together)."""
    name: str = Field(min_length=1, examples=["glucokinase and hexokinases"])
    kind: CatalystKind
    members: list[MoleculeId] = Field(min_length=1,
        examples=[["P19367", "P52789", "P52790", "P35557", "Q2TB90"]])   

# Main class representing the biological processes as a whole.
class Pathway(BaseModel):
    """A biological process."""
    st_id: ReactomeId
    version: int = Field(ge=1, description="Reactome's element version that goes up when the entry changes")
    name: str = Field(min_length=1, examples=["Glycolysis"])
    summary: str = Field(default="", description="Reactome's explanation of the pathways", 
        examples=["Gluconeogenesis converts mitochondrial pyruvate to cytosolic..."])
    category: str = Field(min_length=1, examples=["Energy metabolism"])
    compartments: list[str] = Field(default=[], examples=[["cytosol"]],
        description="Parts of the cell where the pathways' steps take place")
    entry_steps: list[ReactomeId] = Field(min_length=1)
    entry_rule: EntryRule
    papers_per_year: list[PaperCount] = Field(default=[],
        description="Papers about the pathway and its steps, per year")
    
    @computed_field(description="Pathway diagram url")
    @property
    def diagram_url(self) -> str:
        return f"{REACTOME_EXPORTER}/diagram/{self.st_id}.png"

# Main class representing each step of the biological processes.
class Reaction(BaseModel):
    """One step of a pathway."""
    st_id: ReactomeId
    version: int = Field(ge=1, examples=[7])
    name: str = Field(min_length=1, 
        examples=["HK1,2,3,GCK,HKDC1 phosphorylate Glc to form G6P"])
    summary: str = Field(default="", description="Reactome's explanation of the reaction")
    pathway_ids: list[ReactomeId] = Field(min_length=1, 
        description="Pathways the step belongs to")
    preceding: list[ReactomeId] = Field(default=[], 
        description="Immediate preceding steps (which, for certain cases, can contain ids from reactions outside of the database")
    following: list[ReactomeId] = Field(default=[], 
        description="Immediate following steps from the stored reactions (built from preceding)")
    inputs: list[MoleculeId] = Field(default=[], 
        examples=[["CHEBI:4167", "CHEBI:30616"]])
    outputs: list[MoleculeId] = Field(default=[], 
        examples=[["CHEBI:58225", "CHEBI:456216", "CHEBI:15378"]])
    catalysts: list[CatalystGroup] = Field(default=[], 
        description="Empty when the step needs no enzyme")
    has_backup: bool = Field(default=False,
            description="True if one of its catalysts is a set with more than one member")
    compartments: list[str] = Field(default=[], examples=[["cytosol"]])
    papers_per_year: list[PaperCount] = Field(default=[],
        description="Papers about the reactions per year")
    
    @computed_field(description="Reaction diagram url: inputs, outputs and catalyst")
    @property
    def image_url(self) -> str:
        return f"{REACTOME_EXPORTER}/reaction/{self.st_id}.png"

# Auxiliary class with extra protein information that is not shared with the other molecules.
class ProteinInfo(BaseModel):
    """Extra information about the reaction's proteins."""
    protein_id: str = Field(min_length=6, examples=["P19367"])
    full_name: str = Field(min_length=1, examples=["Hexokinase-1"])
    gene_id: GeneId | None = None
    function: str = Field(default="", description="The protein's function description")
    locations: list[str] = Field(default=[], examples=[["Cytoplasm, cytosol"]])
    length: int = Field(ge=1, examples=[917], description="Number of amino acids")
    diseases: list[str] = Field(default=[], examples=[["Retinitis pigmentosa 79"]])
    disease_variant_count: int = Field(default=0, ge=0, examples=[7],
        description="Number of variants that are linked to a disease")
    papers_per_year: list[PaperCount] = Field(default=[], description="Papers about the proteins per year")
    version: int = Field(ge=1, examples=[264])

    @computed_field(description="Link to the protein's interactive 3D structure web page")
    @property
    def structure_page_url(self) -> str | None:
        return f"https://alphafold.ebi.ac.uk/entry/AF-{self.protein_id}-F1"

# Main class representing the molecules that intervene in biological reactions.
class Molecule(BaseModel):
    """A protein or a small molecule that takes part in pathways' steps."""
    mol_id: MoleculeId
    kind: MoleculeKind
    name: str = Field(min_length=1, examples=["HK1", "ATP"])
    is_common: bool = Field(default=False,
        description="True for common molecules (ATP, ADP, water...), left out of rankings")
    step_count: int = Field(default=0, ge=0, description="Number of stored steps it takes part in")
    pathway_count: int = Field(default=0, ge=0, description="Number of stored pathways it takes part in")
    protein: ProteinInfo | None = Field(default=None, description="Extra protein data, which is null for small molecules")

# Auxiliary class related to the related genes (evolved from the same gene).
class Paralogue(BaseModel):
    gene_id: GeneId
    symbol: str | None = Field(default=None, examples=["HK2"])
    identity: float = Field(ge=0, le=100,
        description="Percentage of this gene's protein that is identical to the related one")
    stored: bool = Field(default=False, description="True if the related gene has an entry in the database")

# Main class representing the human genes that codify the pathway's proteins.
class Gene(BaseModel):
    """A human gene."""
    gene_id: GeneId
    version: int = Field(ge=1, examples=[27])
    symbol: str = Field(min_length=1, examples=["HK1"])
    chromosome: ChromosomeKind | None = Field(default=None, examples=["10", "X", "MT"],
        description="The chromosome the gene belongs to (including mitochondrial DNA)")
    length: int = Field(ge=1, examples=[133514], description="Size of the gene in nucleotides")
    proteins: list[MoleculeId] = Field(default=[], description="Stored proteins encoded by this gene")
    paralogues: list[Paralogue] = Field(default=[], description="Related genes in the human genome")
 
class EtlRun(BaseModel):
    """One execution of an ETL. Stored in the database: it is also the log of the run."""
    run_id: str
    source: str
    status: RunStatus
    force: bool = Field(default=False, description="True if the release check was ignored, used by admin")
    release: str | None = Field(default=None, examples=["99"], description="Release of this run's source")
    started_at: AwareDatetime
    finished_at: AwareDatetime | None = None
    items: int = 0
    fetched: int = 0
    inserted: int = 0
    updated: int = 0
    missing: int = Field(default=0, description="Items the source can't access")
    errors: list[str] = []

class SourceHealth(BaseModel):
    last_run_status: RunStatus | None
    last_checked: AwareDatetime | None = Field(
        description="Last time the source was checked (data up to date, success/skipped).")
    last_changed: AwareDatetime | None = Field(
        description="Last time data was loaded from the source (success)")
    last_error: str | None
    release: str | None = Field(default=None, description="Release of the stored data")

class Health(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["ok", "unavailable"]
    sources: dict[str, SourceHealth]

# Page versions of the previous classes.
class PathwayPage(BaseModel):
    items: list[Pathway]
    total: int
    limit: int
    offset: int

class ReactionPage(BaseModel):
    items: list[Reaction]
    total: int
    limit: int
    offset: int

class MoleculePage(BaseModel):
    items: list[Molecule]
    total: int
    limit: int
    offset: int

class GenePage(BaseModel):
    items: list[Gene]
    total: int
    limit: int
    offset: int

class EtlRunPage(BaseModel):
    items: list[EtlRun]
    total: int
    limit: int
    offset: int