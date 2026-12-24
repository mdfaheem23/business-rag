from docling.chunking import HybridChunker
from docling_core.transforms.chunker.hierarchical_chunker import (ChunkingDocSerializer,ChunkingSerializerProvider)
from docling_core.transforms.serializer.markdown import MarkdownTableSerializer
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer

class MarkodwnTables(ChunkingSerializerProvider):
    def get_serializer(self,doc):
        return ChunkingDocSerializer(doc=doc,table_serializer = MarkdownTableSerializer())

chunker = HybridChunker(serializer_provider=MarkodwnTables())

class Chunker():
    def __init__(self,model_name="BAAI/bge-small-en-v1.5",max_tokens=512):
        tok = HuggingFaceTokenizer.from_pretrained(model_name,max_tokens)
        self.chunker = HybridChunker(tokenizer=tok,serializer_provider=MarkodwnTables())

    def chunks(self,doc,meta):
        records = []
        for ch in self.chunker.chunk(dl_doc=doc):
            prov = ch.meta.doc_items[0].prov
            records.append({
                **meta,
                "page": prov[0].page_no if prov else None,
                "text" : ch.text,
                "embed_text" : self.chunker.contextualize(ch)
            })
        return records