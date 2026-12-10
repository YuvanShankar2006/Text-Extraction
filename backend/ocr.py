from pathlib import Path
import os

import fitz
import pytesseract
import cv2 
import numpy as np
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

tesseract_cmd = os.getenv("TESSERACT_CMD")
if tesseract_cmd:
    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd


def preprocess_image(image):
    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
    denoised=cv2.GaussianBlur(gray,(3,3),0)
    processed=cv2.threshold(denoised,0,255,cv2.THRESH_BINARY+cv2.THRESH_OTSU)[1]
    return processed

def extract_text(image):
    processed=preprocess_image(image)
    text=pytesseract.image_to_string(processed,lang="eng",config="--psm 6")
    return text
    
def extract_text_from_image(image_path):
    image=cv2.imread(str(image_path))
    if image is None:
        raise ValueError(f"Cannot read image : {image_path}")
    return extract_text(image)

def extract_text_from_pdf(pdf_path):
    document=fitz.open(pdf_path)
    extracted_text=[]
    for page_no,page in enumerate(document,start=1):
        pix=page.get_pixmap(
            matrix=fitz.Matrix(2,2),alpha=False
        )
        image_bytes=pix.tobytes("png")
        image=cv2.imdecode(np.frombuffer(image_bytes,dtype=np.uint8),cv2.IMREAD_COLOR)
        extracted_text.append(f"\n\n PAGE {page_no}\n\n {extract_text(image)}\n\n")
    document.close()
    return "".join(extracted_text)

def save_text(text, output_path):
    with open(output_path, "w", encoding="utf-8") as file:
        file.write(text)

    print(f"Text saved to: {output_path}")

if __name__ == "__main__" :
    filepath=input("Enter your Filepath :").strip().strip('"')
    path=Path(filepath)
    if not path.exists():
        print("File not Found")
        exit()
    if path.suffix.lower()==".pdf":
        text=extract_text_from_pdf(path)
    else:
        text=extract_text_from_image(path)
    print("\nText Extraction Complete !")
    output_dir=BASE_DIR / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file=output_dir / f"{path.stem}.txt"
    counter=1
    while output_file.exists():
        output_file=output_dir / f"{path.stem}_{counter}.txt"
        counter+=1
    save_text(text,output_file)
