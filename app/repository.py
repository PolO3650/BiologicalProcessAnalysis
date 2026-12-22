"""Storage layer on MongoDB with asynchronous methods."""
import uuid
from datetime import datetime, timezone
from fastapi import Request
from pymongo import UpdateOne
from pymongo.asynchronous.database import AsyncDatabase, AsyncCollection
from app.schemas import Pathway, ProteinInfo, Reaction, Molecule, Gene, EtlRun, SourceHealth

NO_ID = {"_id": 0}

class AlreadyExists(Exception):
    pass

class NotFound(Exception):
    pass

class MongoRepository:
    # Adapted to have entries for all the model's entities.
    def __init__(self, db: AsyncDatabase) -> None:
        self.pathways = db.pathways
        self.reactions = db.reactions
        self.molecules = db.molecules
        self.genes = db.genes
        self.runs = db.etl_runs

    # Shows the used categories that classify the accepted pathways.
    async def list_categories(self) -> list[str]:
        return sorted(await self.pathways.distinct("category"))
    
    # All pathway functions.
    async def get_pathway(self, st_id: str) -> Pathway:
        doc = await self.pathways.find_one({"st_id": st_id}, NO_ID)
        if doc is None: raise NotFound(st_id)
        return Pathway(**doc)
    
    # Category added to be able to get pathways from specific groups in this classification.
    async def list_pathways(self, limit: int, offset: int,
            category: str | None = None) -> tuple[list[Pathway], int]:
        query = {} if category is None else {"category": category}
        cursor = (self.pathways.find(query, NO_ID)
            .sort([("category", 1), ("name", 1)]).skip(offset).limit(limit))
        items = [Pathway(**doc) async for doc in cursor]
        return items, await self.pathways.count_documents(query)
    
    # Category added to be able to get pathways from specific groups in this classification.
    async def all_pathways(self, category: str | None = None) -> list[Pathway]:
        query = {} if category is None else {"category": category}
        return [Pathway(**doc) async for doc in 
            self.pathways.find(query, NO_ID).sort([("category", 1), ("name", 1)])]

    # All reaction functions.
    async def get_reaction(self, st_id: str) -> Reaction:
        doc = await self.reactions.find_one({"st_id": st_id}, NO_ID)
        if doc is None: raise NotFound(st_id)
        return Reaction(**doc)
    
    # Auxiliary method used to both check if the pathway and/or the molecule passed exist and build the query for the filter if it's not None, added to avoid code repetition. 
    async def _reaction_query(self, pathway_id: str | None, mol_id: str | None = None) -> dict:
        query = {}
        if pathway_id is not None:
            try:
                await self.get_pathway(pathway_id)
            except NotFound:
                raise NotFound(f"Pathway '{pathway_id}'") from None
            query["pathway_ids"] = pathway_id
        if mol_id is not None:
            try:
                await self.get_molecule(mol_id)
            except NotFound:
                raise NotFound(f"Molecule '{mol_id}'") from None
            query["participants"] = mol_id
        return query
    
    # Pathway and molecule ids added to be able to get reactions only from a specific pathway or containing specific molecules.
    async def list_reactions(self, limit: int, offset: int, pathway_id: str | None = None, 
        mol_id: str | None = None) -> tuple[list[Reaction], int]:
        query = await self._reaction_query(pathway_id, mol_id)
        cursor = self.reactions.find(query, NO_ID).sort("name").skip(offset).limit(limit)
        items = [Reaction(**doc) async for doc in cursor]
        return items, await self.reactions.count_documents(query)
    
    # Pathway and molecule ids added to be able to get reactions only from a specific pathway or containing specific molecules.
    async def all_reactions(self, pathway_id: str | None = None, 
        mol_id: str | None = None) -> list[Reaction]:
        query = await self._reaction_query(pathway_id, mol_id)
        return [Reaction(**doc) async for doc in 
            self.reactions.find(query, NO_ID).sort("name")]
    
    # All molecule methods.
    async def get_molecule(self, mol_id: str) -> Molecule:
        doc = await self.molecules.find_one({"mol_id": mol_id}, NO_ID)
        if doc is None: raise NotFound(mol_id)
        return Molecule(**doc)
    
    # Auxiliary method used to build the query, taking into account if we want proteins, others or all molecules, and if we want to take into account common molecules (ATP, water, ..) (only them, excluding them or everything), added to avoid code repetition. 
    def _molecule_query(self, kind: str | None, is_common: bool | None) -> dict:
        query = {}
        if kind is not None: query["kind"] = kind
        if is_common is not None: query["is_common"] = is_common
        return query
    
    # Kind added to be able to get either proteins or other molecules, and is_common, to take common molecules into account or not.
    async def list_molecules(self, limit: int, offset: int,
        kind: str | None = None, is_common: bool | None = None) -> list[Molecule]:
        query = self._molecule_query(kind, is_common)
        cursor = self.molecules.find(query, NO_ID).sort("name").skip(offset).limit(limit)
        items = [Molecule(**doc) async for doc in cursor]
        return items, await self.molecules.count_documents(query)
    
    # Kind added to be able to get either proteins or other molecules, and is_common, to take common molecules into account or not.
    async def all_molecules(self, kind: str | None = None, is_common: bool | None = None) -> list[Molecule]:
        query = self._molecule_query(kind, is_common)
        return [Molecule(**doc) async for doc in 
            self.molecules.find(query, NO_ID).sort("name")]
    
    # All gene methods.
    async def get_gene(self, gene_id: str) -> Gene:
        doc = await self.genes.find_one({"gene_id": gene_id}, NO_ID)
        if doc is None: raise NotFound(gene_id)
        return Gene(**doc)
    
    # Chromosome added to be able to get genes from a specific chormosome, including mithocondrial DNA.
    async def list_genes(self, limit: int, offset: int,
        chromosome: str | None = None) -> tuple[list[Gene], int]:
        query = {} if chromosome is None else {"chromosome": chromosome}
        cursor = self.genes.find(query, NO_ID).sort("symbol").skip(offset).limit(limit)
        items = [Gene(**doc) async for doc in cursor]
        return items, await self.genes.count_documents(query)

    # Chromosome added to be able to get genes from a specific chormosome, including mithocondrial DNA.
    async def all_genes(self, chromosome: str | None = None) -> list[Gene]:
        query = {} if chromosome is None else {"chromosome": chromosome}
        return [Gene(**doc) async for doc in 
            self.genes.find(query, NO_ID).sort("symbol")]

    async def get_run(self, source: str, run_id: str) -> EtlRun:
        doc = await self.runs.find_one({"source": source, "run_id": run_id}, NO_ID)
        if doc is None: raise NotFound(run_id)
        return EtlRun(**doc)

    async def list_runs(self, source: str, limit: int, offset: int) -> tuple[list[EtlRun], int]:
        query = {"source": source}
        cursor = self.runs.find(query, NO_ID).sort("started_at", -1).skip(offset).limit(limit)
        items = [EtlRun(**doc) async for doc in cursor]
        return items, await self.runs.count_documents(query)
    
    # Propagating the changes done to the EtlRun class (here force replaces past days).
    async def create_run(self, source: str, force: bool) -> EtlRun:
        run = EtlRun(run_id=uuid.uuid4().hex, source=source, status="running",
            force=force, started_at=datetime.now(timezone.utc))
        await self.runs.insert_one(run.model_dump())
        return run

    # Release added to keep track of the used API's version.
    async def finish_run(self, run_id: str, status: str, 
        release: str | None, errors: list[str], **counts) -> None:
        await self.runs.update_one({"run_id": run_id}, {"$set": {
            "status": status, "errors": errors, "release": release,
            "finished_at": datetime.now(timezone.utc), **counts}})
    
    # Fetches the last run that loaded data either completely or partially, which will be checked to decide if a new run can be skipped or not.
    async def last_load(self, source: str) -> EtlRun | None:
        """Obtains the last run of a source that stored data (None if there isn't any)."""
        doc = await self.runs.find_one({"source": source,
            "status": {"$in": ["succeeded", "partial"]}}, NO_ID, sort=[("started_at", -1)])
        return EtlRun(**doc) if doc else None
    
    # Propagating the changes done to the EtlRun class (here checked and changed replace success).
    async def source_health(self, source: str) -> SourceHealth:
        newest_first = [("started_at", -1)]
        last = await self.runs.find_one({"source": source, 
            "status": {"$ne": "running"}}, NO_ID, sort=newest_first)
        checked = await self.runs.find_one({"source": source, 
            "status": {"$in": ["succeeded", "skipped"]}}, NO_ID, sort=newest_first)
        changed = await self.runs.find_one({"source": source,
            "status": "succeeded"}, NO_ID, sort=newest_first)
        return SourceHealth(
            last_run_status=last["status"] if last else None,
            last_checked=checked["finished_at"] if checked else None,
            last_changed=changed["finished_at"] if changed else None,
            last_error=last["errors"][0] if last and last["errors"] else None,
            release=checked["release"] if checked else None)

    # Save methods for each database model, and common upsert (joined as it has the same structure for everyone).
    # Auxiliary method that saves a list of documents in a given collection, used by all the save methods below, specific for each database model.
    async def _upsert(self, collection: AsyncCollection, key: str, documents: list[dict]) -> dict:
        """Idempotent write: running it twice with the same rows changes nothing: inserts the new documents and updates the existent ones."""
        if not documents:
            return {"inserted": 0, "updated": 0}
        # Its general structure allows all save functions to work without changing code (key is always the id of all collections, and set has all the required parameters).
        operations = [UpdateOne({key: document[key]}, 
            {"$set": document}, upsert=True) for document in documents]
        result = await collection.bulk_write(operations, ordered=False)
        return {"inserted": result.upserted_count, "updated": result.modified_count}

    # Pathway store method: passes a list of pathway dictionaries to store in the database.
    async def save_pathways(self, pathways: list[Pathway]) -> dict:
        return await self._upsert(self.pathways, "st_id", # st_id is the key.
            [pathway.model_dump() for pathway in pathways])

    # Reaction store method: passes a list of reaction dictionaries to store in the database, combined with the participants' info that is not present in the reaction class.
    async def save_reactions(self, reactions: list[Reaction], participants: dict[str, list[str]]) -> dict:
        return await self._upsert(self.reactions, "st_id", # st_id is the key.
            [reaction.model_dump() | {"participants": participants[reaction.st_id]} for reaction in reactions])

    # Molecule store method: passes a list of molecule dictionaries to store in the database, excluding the protein information, as this is handled by a separate etl: if we didn't exclude it, we would lose information.
    async def save_molecules(self, molecules: list[Molecule]) -> dict:
        return await self._upsert(self.molecules, "mol_id", # mol_id is the key.
            [molecule.model_dump(exclude={"protein"}) for molecule in molecules])

    # Protein complementary info store method: passes a list of protein info dictionaries to store in the database: it has to be handled separately as it's done in a different etl than the molecules (so the molecule always exists) to avoid data loss.
    async def save_protein(self, mol_id: str, protein: ProteinInfo) -> dict:
        return await self._upsert(self.molecules, "mol_id", # mol_id is the key.
            [{"mol_id": mol_id, "protein": protein.model_dump()}])

    # Gene store method: passes a list of gene dictionaries to store in the database.
    async def save_genes(self, genes: list[Gene]) -> dict:
        return await self._upsert(self.genes, "gene_id", # gene_id is the key.
            [gene.model_dump() for gene in genes])

def get_repository(request: Request) -> MongoRepository:
    """FastAPI dependency: a repository bound to the database opened at start-up."""
    return MongoRepository(request.app.state.db)