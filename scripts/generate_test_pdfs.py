"""
Generates dummy PDF files for testing the dual-format upload feature.
"""
import os
from fpdf import FPDF

def create_pdf(filename, title, content):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=16, style='B')
    pdf.cell(0, 10, txt=title, ln=1, align='C')
    pdf.ln(10)
    pdf.set_font("Arial", size=12)
    pdf.multi_cell(0, 8, txt=content)
    pdf.output(filename)
    print(f"✅ Generated {filename}")

def main():
    out_dir = "test_upload_files"
    os.makedirs(out_dir, exist_ok=True)
    
    docs = [
        ("L1_Public_Test.pdf", "Public Announcement: AcmeCorp Annual Gathering", 
         "This is a public announcement for all AcmeCorp employees and contractors.\n\n"
         "We are thrilled to announce that the annual company gathering will take place on Friday, July 17th. "
         "All employees, interns, and their immediate family members are warmly invited to attend. "
         "The event will feature guest speakers, team-building exercises, and a catered lunch. "
         "Please review the attached schedule for transportation details. Participation is entirely voluntary, "
         "but we encourage everyone to join in and celebrate our collective success this year!"),
        
        ("L2_Internal_Test.pdf", "Internal Engineering Specs: API v2.0", 
         "INTERNAL USE ONLY: Engineering Department\n\n"
         "This document outlines the architectural specifications for the upcoming v2.0 API endpoints. "
         "The new architecture introduces a GraphQL layer over our existing REST microservices to reduce payload size "
         "by 40%. The deprecation of v1.0 endpoints will begin next quarter. "
         "Engineers are expected to migrate their dependent services by Q3. "
         "Please ensure all commit messages reference the relevant JIRA tickets under the 'APIV2' epic. "
         "Do not share these endpoints or tokens outside of the engineering department network."),
        
        ("L3_Confidential_Test.pdf", "Confidential HR Report: Q2 Performance", 
         "CONFIDENTIAL: Human Resources & Direct Managers Only\n\n"
         "This document contains sensitive performance review summaries for Q2. "
         "The engineering division saw a 12% increase in overall productivity metrics, but the sales department "
         "missed quotas by 4%. Due to budget constraints, merit increases will be capped at 3% company-wide. "
         "However, top performers in the backend infrastructure team have been fast-tracked for promotions to Senior roles. "
         "Attached are the detailed compensation adjustments and promotion tracks. "
         "Unauthorized distribution of this document is grounds for immediate termination."),
        
        ("L4_Executive_Test.pdf", "Executive Board Minutes: Project Titan", 
         "STRICTLY EXECUTIVE: C-Suite and Board of Directors\n\n"
         "This document details the highly sensitive strategic discussion regarding 'Project Titan' - the upcoming hostile "
         "acquisition of our primary competitor, DataFortress Inc. "
         "The valuation is currently estimated at $85M USD, to be funded via an all-cash offer. "
         "Legal counsel has warned of a high risk of regulatory scrutiny from the FTC due to antitrust concerns. "
         "We must maintain absolute secrecy to prevent insider trading risks or market panic. "
         "If this information leaks prior to the Q4 earnings call, the acquisition will be terminated.")
    ]
    
    for filename, title, content in docs:
        create_pdf(os.path.join(out_dir, filename), title, content)
        
    print(f"\n🎉 Test files successfully generated in ./{out_dir}/")

if __name__ == "__main__":
    main()
