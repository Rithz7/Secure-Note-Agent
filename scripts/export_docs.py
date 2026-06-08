"""
Export Synthetic Corpus to DOCX and PDF Files.

This script takes the hardcoded synthetic documents, cleans up the markdown
symbols (like **, #, ---), and exports them as actual .docx and .pdf files.
"""
import os
import sys
import re

try:
    import docx
    from fpdf import FPDF
except ImportError:
    print("Please install python-docx and fpdf2: pip install python-docx fpdf2")
    sys.exit(1)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.synthetic_corpus import get_all_documents

LEVEL_NAMES = {
    1: "L1_PUBLIC",
    2: "L2_INTERNAL",
    3: "L3_CONFIDENTIAL",
    4: "L4_EXECUTIVE"
}

def clean_markdown(text):
    """Remove markdown formatting to make it look like plain text."""
    # Remove bold/italic (**, *, __, _)
    text = re.sub(r'\*{1,2}([^\*]+)\*{1,2}', r'\1', text)
    text = re.sub(r'_{1,2}([^_]+)_{1,2}', r'\1', text)
    # Remove headers (#)
    text = re.sub(r'^#+\s*', '', text, flags=re.MULTILINE)
    # Remove horizontal rules (---)
    text = re.sub(r'^-{3,}$', '', text, flags=re.MULTILINE)
    # Clean up multiple newlines
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()

def create_docx(file_path, text):
    doc = docx.Document()
    for paragraph in text.split('\n\n'):
        if paragraph.strip():
            doc.add_paragraph(paragraph.strip())
    doc.save(file_path)

class PDF(FPDF):
    pass

def create_pdf(file_path, text):
    pdf = PDF()
    pdf.add_page()
    pdf.set_font("Arial", size=11)
    
    # Process text in chunks or lines to avoid breaking boundaries
    for paragraph in text.split('\n\n'):
        if paragraph.strip():
            # Use multi_cell for wrapping text
            pdf.multi_cell(0, 5, txt=paragraph.strip().encode('latin-1', 'replace').decode('latin-1'))
            pdf.ln()
            
    pdf.output(file_path)

def clear_old_markdowns(base_dir):
    for root, dirs, files in os.walk(base_dir):
        for file in files:
            if file.endswith('.md'):
                os.remove(os.path.join(root, file))

def export_documents(base_dir="sample_documents"):
    print(f"Exporting documents to {base_dir} in .docx and .pdf formats...")
    if not os.path.exists(base_dir):
        os.makedirs(base_dir)
        
    clear_old_markdowns(base_dir)

    all_docs = get_all_documents()
    
    total_docs = 0
    for level, docs in all_docs.items():
        level_dir = os.path.join(base_dir, LEVEL_NAMES[level])
        if not os.path.exists(level_dir):
            os.makedirs(level_dir)
            
        for doc_name, content in docs.items():
            # Clean text
            clean_text = clean_markdown(content)
            
            # Sanitize filename
            safe_name = doc_name.replace(" ", "_").replace("/", "-").replace("(", "").replace(")", "").replace(":", "")
            
            docx_path = os.path.join(level_dir, safe_name + ".docx")
            pdf_path = os.path.join(level_dir, safe_name + ".pdf")
            
            create_docx(docx_path, clean_text)
            create_pdf(pdf_path, clean_text)
            
            print(f"  ✅ Wrote {docx_path} and {pdf_path}")
            total_docs += 1
            
    print(f"\n🎉 Successfully exported {total_docs} documents in both formats!")

if __name__ == "__main__":
    export_documents()
