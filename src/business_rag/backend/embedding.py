from sentence_transformers import SentenceTransformer


class Embedder:

    def __init__(self,model_name="BAAI/bge-small-en-v1.5"):
        self.model = SentenceTransformer(model_name)

    def embed_query(self,query):
        return self.model.encode(query,normalize_embeddings=True).tolist()

    def embed(self,records):

        records = [record for record in records if record.get("embed_text") ]
        embeddings = self.model.encode([r["embed_text"] for r in records],show_progress_bar=True,normalize_embeddings=True)

        for r,v in zip(records,embeddings):
            r["vector"] = v.tolist()
        
        return records
