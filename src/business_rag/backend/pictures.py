from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_groq import ChatGroq
import base64

llm = ChatGroq(model="qwen/qwen3.8-27b", max_retries=10)

def describe_picture(d):
    for element in d:
        if element.get("type") == "picture":
            b64 = base64.b64encode(open(element["image"],"rb").read()).decode()
            response = llm.invoke([{"role":"user","content":[
                {"type" : "text","text":"Describe the image in brief all details numbers and labels"},
                {"type" : "image_url","image_url":{"url": f"data:image/png;base64,{b64}"}}
            ]}])
            element["text"] = response.content
            element["embed_text"] = response.content

    return d
