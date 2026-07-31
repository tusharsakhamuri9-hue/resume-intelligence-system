"""
Resume Intelligence System — Streamlit App
Upload a resume (.pdf or .docx), optionally paste a job description,
and get a scored ATS-friendliness report.

Run with:
    streamlit run app.py
"""

import tempfile
from pathlib import Path

import streamlit as st

from core.extractor import extract
from core.scorer import analyze_resume

st.set_page_config(
    page_title="Resume Intelligence — ATS Checker",
    page_icon="📄",
    layout="wide",
)

LEVEL_STYLE = {
    "good": ("✅", "#16a34a"),
    "warning": ("⚠️", "#d97706"),
    "critical": ("❌", "#dc2626"),
}


def grade_color(grade: str) -> str:
    return {
        "A": "#16a34a", "B": "#65a30d", "C": "#d97706",
        "D": "#ea580c", "F": "#dc2626",
    }.get(grade, "#6b7280")


def render_score_header(report: dict):
    col1, col2, col3, col4 = st.columns([1.2, 1, 1, 1])
    with col1:
        st.markdown(
            f"""
            <div style="text-align:center; padding: 1rem; border-radius: 12px;
                        background: linear-gradient(135deg, {grade_color(report['grade'])}22, transparent);
                        border: 2px solid {grade_color(report['grade'])};">
                <div style="font-size: 2.6rem; font-weight: 800; color: {grade_color(report['grade'])};">
                    {report['overall_score']}
                </div>
                <div style="font-size: 0.85rem; color: #6b7280;">ATS Score / 100</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col2:
        st.metric("Grade", report["grade"])
    with col3:
        st.metric("Critical Issues", report["critical_count"])
    with col4:
        st.metric("Warnings", report["warning_count"])


def render_category(cat_key: str, cat: dict):
    with st.expander(
        f"**{cat['label']}** — {cat['score']}/100  (weight {int(cat['weight']*100)}%)",
        expanded=cat["score"] < 70,
    ):
        st.progress(min(max(cat["score"], 0), 100) / 100)
        for f in cat["findings"]:
            icon, color = LEVEL_STYLE[f["level"]]
            st.markdown(
                f"<div style='margin:4px 0;'>{icon} "
                f"<span style='color:{color}'>{f['message']}</span></div>",
                unsafe_allow_html=True,
            )


def main():
    st.title("📄 Resume Intelligence System")
    st.caption(
        "An NLP-powered ATS-friendliness checker. Upload a resume "
        "(.pdf or .docx) and optionally paste a job description for a "
        "keyword-match score."
    )

    with st.sidebar:
        st.header("Upload")
        uploaded = st.file_uploader(
            "Resume file", type=["pdf", "docx"],
            help="PDF or Word (.docx) resumes are supported.",
        )
        st.markdown("---")
        st.subheader("Job Description (optional)")
        job_description = st.text_area(
            "Paste a target job description to get a keyword-match score",
            height=200,
            placeholder="Paste the job posting text here...",
        )
        analyze_clicked = st.button("Analyze Resume", type="primary", use_container_width=True)
        st.markdown("---")
        st.caption(
            "This tool runs a rule-based NLP analysis locally — no data "
            "is sent to any external service."
        )

    if not analyze_clicked:
        st.info("👈 Upload a resume in the sidebar and click **Analyze Resume** to get started.")
        with st.expander("What does this tool check?"):
            st.markdown(
                """
- **File & Format Compatibility** — tables, images, headers/footers, scanned PDFs, multi-column layouts
- **Contact Information** — email, phone, LinkedIn
- **Standard Section Headings** — Summary, Experience, Education, Skills, Projects, Certifications
- **Content Quality** — strong action verbs, quantifiable achievements, passive voice, bullet length
- **Keyword Optimization** — buzzword/cliché overuse, keyword stuffing, job-description keyword match
- **Readability & Length** — word count and Flesch Reading Ease
- **Formatting Consistency** — date formats, font usage
                """
            )
        return

    if uploaded is None:
        st.warning("Please upload a resume file first.")
        return

    suffix = Path(uploaded.name).suffix.lower()
    if suffix not in (".pdf", ".docx"):
        st.error("Unsupported file type. Please upload a .pdf or .docx file.")
        return

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(uploaded.getvalue())
        tmp_path = tmp.name

    try:
        with st.spinner("Extracting text and structure..."):
            extraction = extract(tmp_path)
        with st.spinner("Running NLP analysis..."):
            report = analyze_resume(extraction, job_description)
    except Exception as e:
        st.error(f"Something went wrong analyzing this file: {e}")
        return
    finally:
        Path(tmp_path).unlink(missing_ok=True)

    st.success(f"Analysis complete for **{uploaded.name}**")
    render_score_header(report)

    st.markdown("### Category Breakdown")
    for cat_key, cat in report["categories"].items():
        render_category(cat_key, cat)

    if report["critical_issues"] or report["warnings"]:
        st.markdown("### 🎯 Priority Fixes")
        shown = 0
        for label, msg in report["critical_issues"]:
            st.markdown(f"❌ **({label})** {msg}")
            shown += 1
            if shown >= 5:
                break
        if shown < 5:
            for label, msg in report["warnings"]:
                st.markdown(f"⚠️ **({label})** {msg}")
                shown += 1
                if shown >= 5:
                    break
    else:
        st.balloons()
        st.success("No issues found — this resume looks well optimized!")

    st.markdown("---")
    import json
    st.download_button(
        "⬇️ Download full report (JSON)",
        data=json.dumps(report, indent=2),
        file_name=f"{Path(uploaded.name).stem}_ats_report.json",
        mime="application/json",
    )


if __name__ == "__main__":
    main()
