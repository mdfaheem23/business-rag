from business_rag.backend.rag import RAG
from business_rag.backend.documents import DocumentLoader
from business_rag.backend.embedding import Embedder
from business_rag.backend.vector_store import VectorStore
from business_rag.backend.ledger import Ledger
from business_rag.backend.cache import Cache

try:
    embedder = Embedder()
    vector_db = VectorStore()
    ledger = Ledger()
    cache = Cache()

except Exception as e:
    print("The Error is :",e)

def start(user_id,question,role):
    try:
        docs = DocumentLoader().documents("src",skip=vector_db.stored_files())

        if docs:
                vector_db.upsert(embedder.embed(docs))

        rag = RAG(vector_db,embedder,ledger,cache)

        response =rag.ask(user_id,question,role)
        print(response)
        vector_db.client.close()
        return response
    except Exception as e:
         print("The Error is from main.py and it is ",e)