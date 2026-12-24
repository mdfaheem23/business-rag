from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.datamodel.accelerator_options import AcceleratorOptions, AcceleratorDevice
from pathlib import Path
from langchain_groq import ChatGroq
from business_rag.backend.chunking import Chunker
from business_rag.backend.pictures import describe_picture

class DocumentLoader:

    def __init__(self,max_token=512):
        opts = PdfPipelineOptions(generate_picture_images=True, do_ocr=False, accelerator_options=AcceleratorOptions(device=AcceleratorDevice.CPU))
        self.converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
        self.chunker = Chunker(max_tokens=max_token)
        
    def documents(self,path:str,skip=()):
        records = []

        documents_path = Path(path)
        img_dir = documents_path / "images"
        img_dir.mkdir(parents=True, exist_ok=True)

        documents = documents_path.glob("data/*/*.pdf")

        for document in documents:

            access_name = document.parent.name
            if (access_name,document.name) in skip:   # already in the database
                continue
            doc = self.converter.convert(document).document
            meta = {"source":document.name,"access":access_name}

            records += self.chunker.chunks(doc,meta)

            for i,picture in enumerate(doc.pictures):
                # skip logos and icons
                if (img := picture.get_image(doc)) and min(img.size) >= 100:
                    p = str(img_dir / f"{document.stem}_document_{i}.png")
                    img.save(p)
                    records.append({**meta,"type":"picture","page":picture.prov[0].page_no if picture.prov else None,
                                    "image":p})

        updated_records = describe_picture(records)

        return updated_records
