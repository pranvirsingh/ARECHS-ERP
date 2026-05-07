#!/usr/bin/env python3
"""Generate PDF: Why PostgreSQL for ARECHS"""

from fpdf import FPDF

class Report(FPDF):
    def header(self):
        if self.page_no() > 1:
            self.set_font("Helvetica", "I", 8)
            self.set_text_color(120, 120, 120)
            self.cell(0, 8, "ARECHS  |  Database Selection Rationale", align="R")
            self.ln(12)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(150, 150, 150)
        self.cell(0, 10, f"Page {self.page_no()}/{{nb}}", align="C")

    def section_title(self, title):
        if self.get_y() > 230:
            self.add_page()
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(30, 30, 30)
        self.cell(0, 10, title)
        self.ln(6)
        self.set_draw_color(60, 60, 60)
        self.set_line_width(0.4)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(6)

    def subsection(self, title):
        if self.get_y() > 250:
            self.add_page()
        self.set_font("Helvetica", "B", 11)
        self.set_text_color(50, 50, 50)
        self.cell(0, 8, title)
        self.ln(7)

    def body_text(self, text):
        self.set_font("Helvetica", "", 10)
        self.set_text_color(40, 40, 40)
        self.multi_cell(0, 5.5, text)
        self.ln(3)

    def bullet(self, text):
        self.set_font("Helvetica", "", 10)
        self.set_text_color(40, 40, 40)
        self.cell(6, 5.5, "-")
        self.multi_cell(0, 5.5, text)
        self.ln(1)

    def table_row(self, cells, bold=False, fill=False):
        style = "B" if bold else ""
        col_widths = [48, 38, 38, 38, 38]
        h = 7
        if fill:
            self.set_fill_color(240, 240, 240)
        self.set_font("Helvetica", style, 8.5)
        self.set_text_color(30, 30, 30)
        for i, cell in enumerate(cells):
            self.cell(col_widths[i], h, cell, border=0, fill=fill, align="L" if i == 0 else "C")
        self.ln(h)


pdf = Report()
pdf.alias_nb_pages()
pdf.set_auto_page_break(auto=True, margin=20)
pdf.add_page()

# ── Title page ──
pdf.ln(30)
pdf.set_font("Helvetica", "B", 26)
pdf.set_text_color(20, 20, 20)
pdf.cell(0, 14, "Database Selection for ARECHS", align="C")
pdf.ln(12)
pdf.set_font("Helvetica", "", 13)
pdf.set_text_color(80, 80, 80)
pdf.cell(0, 8, "Why PostgreSQL, and what we considered", align="C")
pdf.ln(30)

pdf.set_font("Helvetica", "", 10)
pdf.set_text_color(60, 60, 60)
pdf.cell(0, 6, "Prepared by: Shaurya Jain", align="C")
pdf.ln(6)
pdf.cell(0, 6, "April 2026", align="C")
pdf.ln(20)

pdf.set_font("Helvetica", "", 10)
pdf.set_text_color(80, 80, 80)
pdf.multi_cell(0, 5.5,
    "This document explains the reasoning behind choosing PostgreSQL as the database "
    "for ARECHS, our unified ERP platform. It covers what alternatives were considered, "
    "where each has genuine strengths, and why PostgreSQL fits our architecture, our "
    "Tally integration requirements, and our path to cloud deployment.",
    align="C")

# ── Page 2: Requirements + Comparison ──
pdf.add_page()

pdf.section_title("1. What ARECHS Needs from a Database")

pdf.body_text(
    "ARECHS consolidates 15 modules across four companies (RMCPL, SCPL, CETL, RREPL) "
    "into a single platform. The data model is deeply relational: a dispatch advice references "
    "a customer, links to an invoice, ties to a Tally voucher, and passes through a multi-step "
    "approval chain."
)

pdf.body_text(
    "Critically, Tally Prime Gold is the legal source of truth for all financial records. "
    "Every Tally voucher must have a matching ARECHS row. ARECHS currently reads from Tally "
    "and will eventually write back to it. This means the database must handle financial "
    "reconciliation data with absolute strictness: a silently corrupted reference number or "
    "a truncated voucher ID means a mismatch that surfaces during an audit, not at insert time."
)

pdf.body_text("The core requirements are:")
pdf.bullet("Strict data integrity for financial reconciliation against Tally")
pdf.bullet("Relational integrity with foreign keys across 60+ tables and 15 modules")
pdf.bullet("Async compatibility with FastAPI, our API framework")
pdf.bullet("Recursive queries for org tree traversal and reporting hierarchies")
pdf.bullet("Cloud-ready for eventual migration to managed services (AWS RDS, GCP Cloud SQL, Azure)")
pdf.bullet("Zero licensing cost at any scale")
pdf.ln(2)

# Comparison table
pdf.section_title("2. What We Evaluated")

pdf.body_text(
    "We considered four options: PostgreSQL, MongoDB, MySQL, and Microsoft SQL Server. "
    "Each has legitimate strengths. The question was which fits ARECHS specifically."
)

pdf.ln(1)
pdf.set_draw_color(180, 180, 180)
pdf.table_row(["Criteria", "PostgreSQL", "MongoDB", "MySQL", "MSSQL"], bold=True, fill=True)
pdf.table_row(["Relational joins", "Native", "Workarounds", "Native", "Native"])
pdf.table_row(["Async Python", "asyncpg", "Motor", "aiomysql *", "None"], fill=True)
pdf.table_row(["Data strictness", "Strict always", "No FKs", "Loose defaults", "Strict"])
pdf.table_row(["Recursive CTEs", "Yes", "No", "v8.0+, slower", "Yes"], fill=True)
pdf.table_row(["UTF-8 handling", "Real UTF-8", "Native", "3-byte default", "UCS-2/UTF-16"])
pdf.table_row(["Cloud managed", "All 3 clouds", "Atlas + all 3", "All 3 clouds", "Azure best *"], fill=True)
pdf.table_row(["Licensing", "Free", "Free (Comm.)", "Free (Comm.)", "Paid at scale"])
pdf.table_row(["Ecosystem trend", "Growing fast", "Stable", "Stable", "Declining"], fill=True)
pdf.ln(1)
pdf.set_font("Helvetica", "I", 8)
pdf.set_text_color(120, 120, 120)
pdf.cell(0, 5, "* aiomysql is poorly maintained.  MSSQL is available on AWS/GCP but as a heavier, pricier option.")
pdf.ln(6)

# ── MongoDB ──
pdf.section_title("3. The Case for MongoDB, and Why It Doesn't Fit")

pdf.subsection("Where MongoDB excels")
pdf.body_text(
    "MongoDB is the right choice when your data is document-shaped: nested, self-contained "
    "records that rarely need to join with other collections. It scales horizontally out of the "
    "box and handles schema evolution without migrations. If ARECHS were an event log, a CMS, "
    "or a catalog with variable attributes, MongoDB would be a strong pick."
)

pdf.subsection("Why it doesn't work for ARECHS")
pdf.body_text(
    "ERP data is the opposite of document-shaped. A single dispatch advice connects to a "
    "customer record, an invoice, a gate pass, a Tally voucher, and an approval chain. In "
    "MongoDB, you either denormalize (storing copies of customer data inside every DA document, "
    "risking inconsistency in financial records) or run multi-collection lookups that are "
    "slower and harder to maintain than SQL joins."
)
pdf.body_text(
    "Our reporting module includes a text-to-SQL feature that lets users query data in "
    "natural language. This works because SQL is a universal, well-understood query language. "
    "A text-to-aggregation-pipeline equivalent for MongoDB would be significantly more complex "
    "and fragile."
)
pdf.body_text(
    "Financial data also requires strict referential integrity. MongoDB has no foreign key "
    "constraints. Enforcing consistency (every invoice must reference a valid DA, every Tally "
    "voucher must match an ARECHS record) would fall entirely on application code, increasing "
    "the surface area for bugs in the most sensitive part of the system."
)

# ── MySQL: completely rewritten ──
pdf.section_title("4. The Case for MySQL, and Why It Falls Short")

pdf.subsection("Where MySQL excels")
pdf.body_text(
    "MySQL is the world's most deployed open-source database. It is lightweight, fast for "
    "simple read-heavy workloads, and operationally simpler than PostgreSQL in several ways: "
    "it uses threads instead of processes (handling connections without a pooler), replication "
    "setup is trivial, and it runs natively as a Windows service. For a straightforward web "
    "application with standard CRUD operations, MySQL is a solid, proven choice."
)

pdf.body_text(
    "MySQL was the closest alternative to PostgreSQL for ARECHS. It would have worked for "
    "the majority of our modules, which are standard CRUD. The reasons we chose PostgreSQL "
    "fall into two categories: data safety for Tally reconciliation, and long-term positioning."
)

pdf.subsection("Data safety: the Tally reconciliation problem")
pdf.body_text(
    "Tally Prime Gold is the legal source of truth for all financial records across RMCPL, "
    "SCPL, and CETL. ARECHS must match every Tally voucher to an internal record. This "
    "reconciliation depends on exact string matching between Tally reference fields, DA "
    "manual IDs (e.g. RM-090-2627), and invoice numbers in different formats. Tally XML "
    "exports also contain illegal control characters that must be handled cleanly."
)
pdf.body_text(
    "MySQL has historically handled data with loose defaults that are dangerous for this "
    "kind of work:"
)
pdf.bullet(
    "Silent truncation: a string that exceeds a column's length is quietly trimmed instead "
    "of raising an error. A Tally voucher reference stored in a column one character too "
    "short gets silently shortened. The reconciliation can no longer find the match. No "
    "error is raised; the mismatch surfaces weeks later during an audit."
)
pdf.bullet(
    "Character encoding: MySQL's default utf8 charset is actually 3-byte UTF-8, not real "
    "4-byte UTF-8. Tally XML exports contain non-standard characters and control codes. "
    "PostgreSQL uses real UTF-8 by default and rejects malformed input rather than silently "
    "corrupting it."
)
pdf.bullet(
    "Implicit type coercion: MySQL silently converts types during comparisons in ways that "
    "can produce unexpected results. When matching Tally's ALTERID (the incremental sync "
    "cursor) or voucher amounts across systems, exact comparison is essential."
)
pdf.body_text(
    "MySQL 8.0+ introduced strict mode that addresses some of these issues. But strict mode "
    "must be explicitly enabled and maintained. PostgreSQL's behavior is strict by default "
    "and has always been. For a system reconciling against an accounting source of truth, "
    "we want the database that errors on bad data rather than one that must be configured "
    "not to silently accept it."
)

pdf.subsection("Long-term positioning")
pdf.body_text(
    "Beyond data safety, the industry trajectory favors PostgreSQL for new systems:"
)
pdf.bullet(
    "Cloud investment: GCP built AlloyDB (PostgreSQL-compatible, not MySQL-compatible). "
    "AWS Aurora PostgreSQL receives features ahead of Aurora MySQL. Supabase, Neon, and "
    "Tembo are all PostgreSQL-native platforms. The cloud providers are placing their bets "
    "on PostgreSQL as the relational database of the next decade."
)
pdf.bullet(
    "Protocol portability: CockroachDB, YugabyteDB, AlloyDB, and Aurora all speak the "
    "PostgreSQL wire protocol. If ARECHS ever needs to move to a distributed or serverless "
    "database, the application code stays the same. MySQL does not have an equivalent "
    "ecosystem of protocol-compatible alternatives."
)
pdf.bullet(
    "Governance: MySQL is owned by Oracle. PostgreSQL is community-governed with no "
    "corporate owner. For a system we expect to run for 10+ years, not depending on a "
    "single company's roadmap decisions is a meaningful consideration."
)
pdf.bullet(
    "Extensibility: if we later need full-text search across contacts, geospatial queries "
    "for delivery routing, or custom data types, PostgreSQL has built-in extensions "
    "(pg_trgm, PostGIS, custom types). MySQL would require adding separate services."
)

pdf.subsection("What MySQL does better, and why we accept the trade-off")
pdf.body_text(
    "MySQL is operationally simpler in several ways. It uses less memory, handles connections "
    "without a pooler, and sets up replication more easily. These are real advantages. For "
    "ARECHS, we accept the operational overhead of PostgreSQL (connection pooling via "
    "PgBouncer, autovacuum tuning for write-heavy tables, Docker on Windows) because the "
    "data integrity guarantees and ecosystem trajectory outweigh the simpler operations story."
)

# ── MSSQL ──
pdf.section_title("5. The Case for MSSQL, and Why We Moved Away")

pdf.subsection("Where MSSQL excels")
pdf.body_text(
    "SQL Server is a mature, feature-rich database with excellent tooling (SSMS, Power BI "
    "integration, SSIS for ETL). The legacy ERP systems already run on MSSQL, so staying "
    "on it would have meant zero data migration effort. For teams embedded in the Microsoft "
    "ecosystem, it is a natural fit. MSSQL also shares PostgreSQL's strict data handling, "
    "so the Tally reconciliation concern does not apply here."
)

pdf.subsection("Why we chose not to continue with it")
pdf.bullet(
    "No async Python driver. ARECHS is built on FastAPI, which is async-native. pymssql "
    "and pyodbc are both synchronous. Every database call would need a thread pool wrapper, "
    "adding latency and complexity to every endpoint in the system."
)
pdf.bullet(
    "Licensing at scale. SQL Server Express caps at 10GB. With attendance logs, voucher "
    "history, and Tally reconciliation data, ARECHS will exceed that. Standard edition "
    "licensing adds recurring cost with no functional benefit over PostgreSQL."
)
pdf.bullet(
    "Cloud portability. PostgreSQL is a first-class citizen on AWS (RDS, Aurora), GCP "
    "(Cloud SQL, AlloyDB), and Azure (Flexible Server). MSSQL's managed story is strongest "
    "on Azure; AWS and GCP support it but at a higher price point and with fewer options."
)
pdf.bullet(
    "Clean architectural break. The legacy systems accumulated technical debt partly because "
    "of tight coupling to a specific vendor stack. Starting fresh on an open-source database "
    "with broad cloud support gives us more flexibility going forward."
)

# ── Cloud readiness ──
pdf.section_title("6. Cloud Deployment Readiness")

pdf.body_text(
    "ARECHS is designed to move to cloud-managed PostgreSQL when the time comes. The path "
    "is straightforward because PostgreSQL has the widest managed support of any open-source "
    "database."
)

pdf.subsection("Options by cloud provider")
pdf.bullet("AWS: Amazon RDS for PostgreSQL, or Aurora PostgreSQL for higher throughput")
pdf.bullet("GCP: Cloud SQL for PostgreSQL, or AlloyDB for analytics-heavy workloads")
pdf.bullet("Azure: Azure Database for PostgreSQL (Flexible Server)")
pdf.ln(2)

pdf.body_text(
    "All three offer automated backups, point-in-time recovery, read replicas, and "
    "vertical/horizontal scaling. Migration from our current Docker-based deployment "
    "requires changing a connection string and running the existing Alembic migrations "
    "against the new instance. No application code changes."
)

pdf.subsection("What we get from managed PostgreSQL")
pdf.bullet("Automated patching and minor version upgrades")
pdf.bullet("Built-in high availability with failover")
pdf.bullet("Integrated monitoring and alerting")
pdf.bullet("Connection pooling (PgBouncer or provider-native)")
pdf.bullet("Encryption at rest and in transit by default")
pdf.ln(2)

pdf.body_text(
    "This is not hypothetical. The TandemX platform already runs PostgreSQL on GCP Cloud SQL "
    "(the MPS Commercial database). The operational experience from that deployment directly "
    "informs ARECHS's cloud migration plan."
)

# ── Summary ──
pdf.section_title("7. Summary")

pdf.body_text(
    "PostgreSQL was chosen because ARECHS is not a standard web application. It is a "
    "financial system that reconciles against Tally as the legal source of truth. The "
    "database must reject bad data at insert time, not silently accept it. PostgreSQL "
    "does this by default. MySQL must be configured to do it, and its historical defaults "
    "go the other way."
)
pdf.body_text(
    "Beyond data safety, PostgreSQL offers a stronger long-term position: the cloud providers "
    "are investing disproportionately in PostgreSQL-compatible services, the wire protocol is "
    "becoming a portable standard, and the project is community-governed rather than "
    "controlled by a single corporation."
)
pdf.body_text(
    "MongoDB, MySQL, and MSSQL are all capable databases that excel in their respective sweet "
    "spots. For a document-heavy application, MongoDB. For a simple web app, MySQL. For a "
    "Microsoft-native enterprise stack, MSSQL. For a multi-company ERP reconciling against "
    "Tally with cloud deployment ahead, PostgreSQL is the right fit."
)

pdf.ln(2)
pdf.subsection("Known trade-offs we accept")
pdf.bullet("Higher baseline memory usage than MySQL (not material at our current scale)")
pdf.bullet("Connection pooling (PgBouncer) needed at higher concurrency, unlike MySQL")
pdf.bullet("Autovacuum tuning required for write-heavy tables like attendance and vouchers")
pdf.bullet("Runs via Docker on our Windows production server (no native Windows service)")
pdf.ln(2)
pdf.body_text("None of these are blockers. They are manageable operational realities.")

# Output
out_path = "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/ARECHS_Database_Selection.pdf"
pdf.output(out_path)
print(f"PDF saved to: {out_path}")
