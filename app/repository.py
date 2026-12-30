"""Storage layer on MongoDB with asynchronous methods."""
from uuid import uuid4
from datetime import datetime, timezone
from fastapi import Request
from pydantic import BaseModel
from pymongo import ReturnDocument, UpdateOne
from pymongo.errors import DuplicateKeyError
from pymongo.asynchronous.database import AsyncDatabase, AsyncCollection
from app.schemas import EnzymeCoverage, HubOrder, Pathway, ProteinInfo, Reaction, Molecule, Gene, EtlRun, SavedAnalysis, SourceHealth, User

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
        self.users = db.users
        self.refresh_tokens = db.refresh_tokens
        self.analyses = db.analyses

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
        run = EtlRun(run_id=uuid4().hex, source=source, status="running",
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
            "$or": [{"inserted": {"$gt": 0}}, {"updated": {"$gt": 0}}]}, NO_ID, sort=newest_first)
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
    
    # Returns all molecules sorted by steps or pathways (the other breaks the ties), applying filters based on the provided parameters (hub analysis).
    async def list_hubs(self, limit: int, offset: int, sort_by: HubOrder, kind: str | None,
        include_common: bool, min_count: int) -> tuple[list[Molecule], int]:
        # Decides which count to base the first sorting depending on the sort_by parameter, and the first one also decides the minimum value the counts will have (defines the query below, greater than).
        first, second = ("step_count", "pathway_count") if sort_by == "steps" else ("pathway_count", "step_count")
        query = {first: {"$gte": min_count}} # The minimum is for the field we sort by ($gte: greater than or equal).
        # We also allow filtering by only proteins, other molecules or both, and also if we want to include the common molecules or not.
        if kind is not None: query["kind"] = kind
        if not include_common: query["is_common"] = False
        # Lile other list methods, but now sorting by the two counts, and then the name.
        cursor = (self.molecules.find(query, NO_ID)
            .sort([(first, -1), (second, -1), ("name", 1)]).skip(offset).limit(limit))
        items = [Molecule(**doc) async for doc in cursor]
        return items, await self.molecules.count_documents(query)
    
    # Calculates the backup coverage of each enzyme (% of steps with a backup / total steps), and how many had no protein data.
    async def enzyme_coverage(self, pathway_id: str | None = None) -> tuple[list[EnzymeCoverage], int]:
        pipeline = [
            {"$match": await self._reaction_query(pathway_id)}, # Checks if the pathway provided exists (if it's not None) and builds the query with it.
            {"$unwind": "$catalysts"}, # Flattens the catalyst list of every reaction (each catalyst group still has all the reaction information.
            {"$unwind": "$catalysts.members"}, # Flattens the catalyst group if it contains more than one enzyme, and each one still has all the reaction information.
            {"$match": {"catalysts.members": {"$not": {"$regex": "^CHEBI:"}}}}, # Only proteins are accepted, as some complexes include small molecules.
            {"$group": {"_id": {"enzyme": "$catalysts.members", "reaction": "$st_id"}, # Merges entries of enzymes that are repeated in the same reaction (deals with a hypothetical rare case): everyone's has backup is the same so we pick the first one.
                "has_backup": {"$first": "$has_backup"}}},
            {"$group": {"_id": "$_id.enzyme", "steps": {"$sum": 1}, # Combines the data of the same enzime (which can be present in different reactions), counting each appearance it makes and the ones where it has backup (bool to int conversion).
                "covered_steps": {"$sum": {"$cond": ["$has_backup", 1, 0]}}}},
            {"$lookup": {"from": "molecules", "localField": "_id", 
                "foreignField": "mol_id", "as": "molecule"}}, # Joins the enzim data with the protein data to find the disease information, to get the disease count in the protein related info field. 
            {"$unwind": "$molecule"}] # Join is built for one to many relations, so it returns a list with each molecule for every pairing, and we don't want it, so we flatten to extract the single value.
        # Applies the pipeline to every reaction, counts when the enzyme doesn't have protein info (returned below), counts the diseases related and calculates the coverage's fraction of one by dividing the steps with backup by the total of steps. 
        enzymes, without_data = [], 0
        async for row in await self.reactions.aggregate(pipeline):
            protein = row["molecule"].get("protein")
            if protein is None: # Without UniProt data we don't know if it's linked to diseases.
                without_data += 1
                continue
            enzymes.append(EnzymeCoverage(coverage=row["covered_steps"] / row["steps"],
                disease_count=len(protein["diseases"])))
        return enzymes, without_data
    
    # Analyses storage methods: each result is stored once and shared with everyone thanks to a dictionary of the users that ran it and the time when they did.
    # Returns the saved result of an analysis of the provided type (avoids mismatches) with exactly the passed parameters, no matter who ran it.
    async def get_analysis(self, kind: str, params: dict) -> dict | None:
        doc = await self.analyses.find_one({"kind": kind, "params": params})
        return doc["result"] if doc else None

    # Saves the result of the analysis (it has a different format for each one), replacing the previous result if there was one, and updating the user, date history dictionary.
    async def save_analysis(self, username: str, kind: str, params: dict, result: BaseModel) -> None:
        now = datetime.now(timezone.utc)
        await self.analyses.update_one({"kind": kind, "params": params},
            {"$set": {"result": result.model_dump(), f"users.{username}": now},
             "$setOnInsert": {"analysis_id": uuid4().hex}}, upsert=True)

    # Updates the analysis that another user has already done by adding the user to the user, date dictionary with the current time, and if the entry doesn't exist (for the analysis that aren't stored), it makes a new one.
    async def add_to_history(self, username: str, kind: str, params: dict) -> None:
        await self.analyses.update_one({"kind": kind, "params": params},
            {"$set": {f"users.{username}": datetime.now(timezone.utc)},
             "$setOnInsert": {"analysis_id": uuid4().hex}}, upsert=True)

    # Returns a paginated list of the analyses that have the user in their user, date dictionary, sorting by the running date on reverse, newest to oldest (without the result for the history).
    async def list_history(self, username: str, limit: int, offset: int) -> tuple[list[SavedAnalysis], int]:
        query = {f"users.{username}": {"$exists": True}}
        cursor = self.analyses.find(query, {"_id": 0, "result": 0}).sort(f"users.{username}", -1).skip(offset).limit(limit)
        items = [SavedAnalysis(run_at=doc["users"][username], **doc) async for doc in cursor] # Deals with the run date separately as it's nested inside the user, date dictionary.
        return items, await self.analyses.count_documents(query)
    
    # Takes the user out of the user, date dictionary: the result stays for everyone else.
    async def remove_from_history(self, username: str, analysis_id: str) -> None:
        result = await self.analyses.update_one({"analysis_id": analysis_id, f"users.{username}": {"$exists": True}},
            {"$unset": {f"users.{username}": ""}})
        if result.matched_count == 0: raise NotFound(analysis_id)

    # User and token methods.
    async def create_user(self, username: str, password_hash: str, role: str, display_name: str = "") -> User:
        doc = {"username": username, "password_hash": password_hash, "role": role, "display_name": display_name,
            "created_at": datetime.now(timezone.utc), "deleted_at": None} # Added deleted at for graceful deletion (the username stays, it's just unusable after the deletion date by default).
        try:
            await self.users.insert_one(doc)
        except DuplicateKeyError: # The unique index rejects a repeated username.
            raise AlreadyExists(username) from None
        return User(**doc)
    
    async def get_user_record(self, username: str) -> dict | None:
        """The stored document, including the password hash: only for authentication."""
        return await self.users.find_one({"username": username, "deleted_at": None}, NO_ID)
    
    # The server remembers which refresh tokens are still valid.
    async def store_refresh_token(self, jti: str, username: str, expires_at: datetime) -> None:
        await self.refresh_tokens.insert_one({"jti": jti, "username": username, "expires_at": expires_at})

    async def consume_refresh_token(self, jti: str) -> bool:
        """Deletes the token and says if it was there: each refresh token works only once."""
        return await self.refresh_tokens.find_one_and_delete({"jti": jti}) is not None
    
    # Fetches all active users (deleted_at None, we use graceful deletion), if a role is specified it's added to the query. The results are sorted by username, and the corresponding chunk based on offset and limit is extracted and returned along the total number of users.
    async def list_users(self, limit: int, offset: int, role: str | None = None) -> tuple[list[User], int]:
        query = {"deleted_at": None} # Graceful deletion: the active users will have it to None.
        if role is not None: query["role"] = role # We can fetch only normal users or admins.
        cursor = self.users.find(query, NO_ID).sort("username").skip(offset).limit(limit)
        items = [User(**doc) async for doc in cursor]
        return items, await self.users.count_documents(query)

    # Updates the provided user's data (found through its username, only active users), applying the changes (we don't need the id, we don't project for it) and obtaining the document after modificating it, returning it only if was found.
    async def update_user(self, username: str, changes: dict) -> User:
        doc = await self.users.find_one_and_update({"username": username, "deleted_at": None},
            {"$set": changes}, projection=NO_ID, return_document=ReturnDocument.AFTER) # Returns it already changed.
        if doc is None: raise NotFound(username) # The user wasn't found. 
        return User(**doc)

    # Deletes the user gracefully (it is still in the database so no one can pick their name), putting the current date to the deleted_at field after filtering to find the complete data of the passed user, detecting that the user hasn't been found through matched count.
    async def delete_user(self, username: str) -> None:
        """Graceful delete: the user dadta stays, marked with the deletion date."""
        result = await self.users.update_one({"username": username, "deleted_at": None},
            {"$set": {"deleted_at": datetime.now(timezone.utc)}})
        if result.matched_count == 0: raise NotFound(username)

    # Used after changing passwords or deleting users to deal with accounts opened in multiple devices for changes that affect all of them (deletes all of their refresh tokens, not only one). 
    async def revoke_refresh_tokens(self, username: str) -> None:
        """Closes all the sessions of a user."""
        await self.refresh_tokens.delete_many({"username": username})

def get_repository(request: Request) -> MongoRepository:
    """FastAPI dependency: a repository bound to the database opened at start-up."""
    return MongoRepository(request.app.state.db)