from qdrant_client import QdrantClient,models
import uuid
from fastembed import SparseTextEmbedding

class VectorStore:
    def __init__(self,path="qdrant_db",collection="docs",dim=384):
        self.client = QdrantClient(path=path)
        self.collection = collection
        self.bm25 = SparseTextEmbedding("Qdrant/bm25")
        if not self.client.collection_exists(collection):
            try:
                self.client.create_collection(
                collection_name = collection,
                vectors_config = {"dense": models.VectorParams(size=dim, distance=models.Distance.COSINE)},
                sparse_vectors_config = {"sparse": models.SparseVectorParams(modifier=models.Modifier.IDF)}
                )
            except Exception as e:
                print("The Error is : ",e)

    def stored_files(self):
        files, offset = set(), None
        while True:
            points, offset = self.client.scroll(self.collection,limit=256,offset=offset,with_payload=["access","source"])
            files.update((p.payload["access"],p.payload["source"]) for p in points)
            if offset is None:
                return files

    def upsert(self,records):
        try:
            points = [
                models.PointStruct(
                    id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{r["access"]}/{r["source"]}/{r["embed_text"]}")),

                    vector = {"dense": r["vector"], "sparse": models.SparseVector(**next(self.bm25.embed([r["embed_text"]])).as_object())},
                    
                    payload = {k : r.get(k) for k in ("source","access","page","type","text","embed_text")}
                ) for r in records
            ]

            for i in range(0,len(points),256):
                self.client.upsert(collection_name = self.collection,points=points[i:i+256])
        except Exception as e:
            print("The Error is : ",e)

    def search(self,query,query_vector,access,k=3):
        try:
            s = next(self.bm25.query_embed(query))
            access_filter =models.Filter(must=[
                models.FieldCondition(key="access",match=models.MatchValue(value=access))
            ])

            hits = self.client.query_points(
                collection_name = self.collection,
                prefetch = [
                    models.Prefetch(query=query_vector,using="dense",filter=access_filter,limit=20),
                    models.Prefetch(query=models.SparseVector(indices=s.indices.tolist(),values=s.values.tolist()),using="sparse",filter=access_filter,limit=20)
                ],
                query = models.FusionQuery(fusion=models.Fusion.RRF),
                limit = k,
            ).points

            return [{**h.payload,"score":h.score}for h in hits] 

        except Exception as e:
            print("The Error is : ",e)
