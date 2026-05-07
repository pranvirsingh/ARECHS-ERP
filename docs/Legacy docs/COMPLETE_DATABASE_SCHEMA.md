# ARECHS Complete Database Schema Map

## Document Purpose
This document maps every database table across all four systems (Old ERP, Alpha ERP, SmartOffice, and ARECHS) and shows which legacy tables map to which ARECHS tables, what has been migrated, and what gaps remain.

---

## System Inventory

| System | Database(s) | Total Tables | Non-Empty | Tech |
|--------|------------|-------------|-----------|------|
| Old ERP (rmcpl) | rmcpl, RMCPLNew, RmcplN | 222 / 191 / 200 | 167 / 154 / 161 | Classic ASP + MSSQL |
| Alpha ERP | ERP | 278 | 253 | VB.NET + MSSQL |
| SmartOffice (Biometric) | SmartOfficedb | 505 | 158 | MSSQL |
| ProcurementFMS | ProcurementFMS | 10 | 10 | MSSQL |
| **ARECHS** | arechs (Postgres) | **213** | **33 populated** (as of 2026-04-15) | FastAPI + PostgreSQL |

Note: rmcpl, RMCPLNew, and RmcplN are near-identical snapshots. Use `rmcpl` as the canonical source (most rows). SmartOfficedb has 505 tables but most are system/payroll config; only DeviceLogs and Employees matter.

---

## LEGEND

- **MIGRATED** = data exists in ARECHS
- **MODEL EXISTS** = ARECHS table exists but is empty (needs migration script)
- **NO TABLE** = ARECHS has no table for this data (needs new model + migration)
- **IGNORE** = backup table, log table, or test data not worth migrating

---

## 1. ADMIN / MASTERS

### Geography

| Legacy Table | DB | Rows | ARECHS Table | Status | Notes |
|---|---|---|---|---|---|
| Mst_Countries | ERP | 192 | country | MODEL EXISTS | Has 10 rows but needs full load |
| Mst_States | ERP | 251 | state | MODEL EXISTS | Empty |
| Mst_Districts | ERP | 588 | district | MODEL EXISTS | Empty |
| Mst_Districts | rmcpl | 921 | district | MODEL EXISTS | More rows than ERP version, may have dupes |
| (no city table) | - | - | city | MODEL EXISTS | No legacy source, leave empty |

### Organizational Masters

| Legacy Table | DB | Rows | ARECHS Table | Status | Notes |
|---|---|---|---|---|---|
| Mst_Designations | ERP | 106 | adm_designation | MODEL EXISTS | Cols: DESIGNATION_ID, DESIGNATION_NAME, DESIGNATION_LEVEL, RIGHTS_FOR_APPROVALS |
| RMCPL_DESIGNATION_MASTER | rmcpl | 29 | adm_designation | MODEL EXISTS | Different table, fewer rows. Merge with ERP version |
| Mst_Grades | ERP | 8 | adm_grade | MODEL EXISTS | Cols: GRADE_ID, GRADE_NAME |
| RMCPL_DIVISION_MASTER | rmcpl | 30 | adm_division | MODEL EXISTS | Cols: RMCPL_DIVISION_CD, RMCPL_DIVISION_NAME |
| Mst_Divisions | ERP | 8 | adm_division | MODEL EXISTS | Different source, merge |
| RMCPL_INDUSTRY_MASTER | rmcpl | 12 | adm_industry | MODEL EXISTS | Cols: IndID, IndName |
| Mst_IndustryTypes | ERP | 5 | adm_industry | MODEL EXISTS | Merge with rmcpl version |
| RMCPL_AREA_MASTER | rmcpl | 132 | adm_area | MODEL EXISTS | Cols: RMCPL_AREA_CD, RMCPL_AREA_NAME, RMCPL_DISTRICT_CD, RMCPL_REGION_CD |
| RMCPL_REGION_MASTER | rmcpl | 80 | adm_region | MIGRATED (80 rows) | Already in ARECHS |
| Mst_Department | ERP | 36 | adm_department | MODEL EXISTS | |
| Mst_Plants | ERP | 54 | adm_location | MODEL EXISTS | Plant = Location |
| Mst_CostCenter | ERP | 70 | **NO TABLE** | NEEDS NEW MODEL | Critical for cost allocation |
| Mst_CostDepartment | ERP | 23 | **NO TABLE** | NEEDS NEW MODEL | Links to cost center |
| Mst_CostCategorys | ERP | 62 | **NO TABLE** | NEEDS NEW MODEL | Expense categories |

### Trade/Procurement Masters

| Legacy Table | DB | Rows | ARECHS Table | Status | Notes |
|---|---|---|---|---|---|
| Mst_PaymentTerms | ERP | 7 | **NO TABLE** | NEEDS NEW MODEL | LC, DA, DP, LC180, LC90, DA120, Sight LC |
| Mst_INCOTerms | ERP | 2 | **NO TABLE** | NEEDS NEW MODEL | CIF, FOB |
| Mst_IndentTypes | ERP | 156 | inv_indent_type | MODEL EXISTS | Raw Material, Stores & Spares, Stationary, etc. |
| Mst_IndentUOM | ERP | 68 | **NO TABLE** | NEEDS NEW MODEL | BAG, BAL, BDL, BKT, BOT, BOX, BTL, CAN, CTN, etc. |
| Mst_ModeOfDelivery | ERP | 35 | **NO TABLE** | LOW PRIORITY | Transport mode reference |

---

## 2. SALES

### Core Sales Tables

| Legacy Table | DB | Rows | ARECHS Table | Status | Notes |
|---|---|---|---|---|---|
| RMCPL_CUSTOMER_MASTER | rmcpl | 6,147 | sales_contact | MIGRATED (11,464) | Deduped with MPS, ContactSwift, New ERP. legacy_customer_code preserved |
| RMCPL_DAILY_ACTIVITY | rmcpl | 141,762 | sales_daily_activity | MIGRATED (2,000) | Only partial. 139K rows NOT migrated |
| RMCPL_TOUR_PLAN | rmcpl | 83,314 | sales_tour_plan | MODEL EXISTS (0 rows) | Cols: RMCPL_TOUR_CD, USR_CD, COMP_CD, DT, VISIT, VISIT_RSN, VISIT_RMK, PROP_ACTION, APPROVE |
| RMCPL_REQUISITION | rmcpl | 20,228 | sample_requisition / sales_enquiry | MODEL EXISTS | Cols include QTY_REQUIRED, QTY_APPROVED, QTY_PENDING, pack size, customer info |
| RMCPL_QUOTATION_MASTER | rmcpl | 1 | sales_quotation | MODEL EXISTS | Only 1 row in legacy. Low priority |
| RMCPL_SAMPLE_MASTER | rmcpl | 1,384 | sample_requisition | MODEL EXISTS | Product/sample catalog |
| SampleDispatchDetails | rmcpl | 12,151 | (no clear mapping) | NEEDS MAPPING | Sample dispatch tracking |
| CustComplaint + ComplMsgDet | rmcpl | 19 + 303 | sales_customer_complaint / qc_customer_complaint | PARTIAL | Complaints migrated, message thread may be incomplete |

### Sales Relationships (ALL EMPTY)

| Legacy Table | DB | Rows | ARECHS Table | Status | Notes |
|---|---|---|---|---|---|
| Mst_CustomerMoreBankDetails | ERP | 41 | sales_customer_bank | MODEL EXISTS | Bank name, branch, SWIFT, MICR codes |
| Mst_EmpCustAllocations | ERP | 74 | sales_emp_cust_allocation | MODEL EXISTS | Employee-customer territory mapping |
| RMCPL_CUSTOMER_AREA | rmcpl | 1,859 | (enriches sales_contact) | NO DIRECT TABLE | Customer-to-area assignment. Could add area_id FK to sales_contact |
| RMCPL_CUSTOMER_DIV | rmcpl | 6,348 | (enriches sales_contact) | NO DIRECT TABLE | Customer-to-division assignment |
| RMCPL_EMP_AREA | rmcpl | 3,090 | (enriches hr_employee) | NO DIRECT TABLE | Employee territory assignment |
| RMCPL_AGENT_MASTER | rmcpl | 4 | **NO TABLE** | LOW PRIORITY | Only 4 agents |
| RMCPL_DEALER_MASTER | rmcpl | 1 | **NO TABLE** | LOW PRIORITY | Only 1 dealer |
| RMCPL_Budgeted_Sales | rmcpl | 1,018 | **NO TABLE** | NEEDS NEW MODEL | Sales targets by region/customer/employee/month |
| RMCPL_Budgeted_SalesDetails | rmcpl | 1,518 | **NO TABLE** | NEEDS NEW MODEL | Line items of budget |
| RMCPL_ADVANCE_PAYMENT_MASTER | rmcpl | 720 | **NO TABLE** | NEEDS NEW MODEL | Customer advance payments |

---

## 3. PROCUREMENT

| Legacy Table | DB | Rows | ARECHS Table | Status | Notes |
|---|---|---|---|---|---|
| t_Procurement | ERP | 1,847 | proc_purchase_order | MIGRATED (951) | Partial migration |
| t_ProcurementItemDetailUp | ERP | 3,481 | proc_po_item | MODEL EXISTS | ARECHS schema too thin (missing desc, unit, rate) |
| t_VendorMst | ERP | 4,124 | proc_vendor | MIGRATED (4,118) | |
| Mst_Supplier | ERP | 325 | proc_vendor | MIGRATED | Merged with t_VendorMst |
| t_GoodsAndServicesReceipt | ERP | 2,611 | proc_grn | MIGRATED (1,318) | Partial |
| t_GRNItems | ERP | 2,989 | proc_grn_item | MODEL EXISTS | |
| t_GRNItemLots | ERP | 9 | proc_grn_item_lot | MODEL EXISTS | |
| t_BillApproval | ERP | 1,919 | proc_bill_approval | MIGRATED (1,866) | |
| t_Indents | ERP | 15,984 | proc_indent | MODEL EXISTS | |
| t_IndentItemsOrder | ERP | 40,664 | proc_indent_item | MODEL EXISTS | |
| Mst_IndentItems | ERP | 13,614 | (reference for indent items) | LOOKUP TABLE | Item name catalog |
| t_PaymentApproval | ERP | 1,437 | proc_payment_approval | MODEL EXISTS | |
| t_MDItemPaymentDetails | ERP | 3,056 | proc_md_cheque_approval | MODEL EXISTS | Cheque/payment tracking |
| t_ChequeHandover | ERP | 429 | proc_cheque_handover | MODEL EXISTS | |
| t_EntryReleasePayment | ERP | 15 | proc_entry_release_payment | MODEL EXISTS | |
| t_FreightApproval | ERP | 2 | proc_freight_approval | MODEL EXISTS | |
| t_GoodsAcceptance | ERP | 1 | proc_goods_acceptance | MODEL EXISTS | |
| t_GoodsAcceptanceItems | ERP | 1 | proc_goods_acceptance_item | MODEL EXISTS | |
| HelpTicket + HelpTicketLog | ERP | 13 + 23 | proc_help_ticket | MODEL EXISTS | |
| t_QualityControl + Items | ERP | 768 + 772 | proc_quality_inspection | MODEL EXISTS | |

### ProcurementFMS (archived procurement data)

| Legacy Table | DB | Rows | ARECHS Table | Status |
|---|---|---|---|---|
| t_OLdPOFMS | ProcurementFMS | 6,896 | proc_purchase_order | MODEL EXISTS | Older POs |
| t_OLdGRNFMS | ProcurementFMS | 1,934 | proc_grn | MODEL EXISTS | Older GRNs |
| t_OLdBillApprovalFMS | ProcurementFMS | 1,866 | proc_bill_approval | MIGRATED | |
| t_OLdChequeHandoverFMS | ProcurementFMS | 116 | proc_cheque_handover | MODEL EXISTS | |
| t_OLdIndentsFMS | ProcurementFMS | 716 | proc_indent | MODEL EXISTS | |
| t_OLdPaymentProcessFMS | ProcurementFMS | 1,328 | proc_payment_approval | MODEL EXISTS | |
| t_OLdGoodsAcceptanceFMS | ProcurementFMS | 1,470 | proc_goods_acceptance | MODEL EXISTS | |
| t_OLdIMIFMS | ProcurementFMS | 910 | proc_quality_inspection | MODEL EXISTS | IMI = Incoming Material Inspection |
| t_ReceivedMaterialFMS | ProcurementFMS | 2,304 | (no direct map) | LOOKUP | |

---

## 4. PRODUCTION

| Legacy Table | DB | Rows | ARECHS Table | Status | Notes |
|---|---|---|---|---|---|
| t_Productions | ERP | 32,325 | prod_batch | MIGRATED (5,004) | Partial. 27K rows NOT migrated |
| t_ProductionRawMaterials | ERP | (in ERP) | prod_batch_raw_material | MODEL EXISTS | |
| t_ProductRecipe | ERP | 562 | prod_recipe | MIGRATED (563) | |
| t_ProductRecipeItems | ERP | 2,401 | prod_recipe_item | MODEL EXISTS | |
| Mst_Reactors | ERP | 3 | prod_reactor | MODEL EXISTS | Cols: ReactorID, ReactorName, Description |
| Mst_MSReactors | ERP | 4 | prod_reactor | MODEL EXISTS | MS plant reactors, merge |
| Mst_SOP | ERP | 11 | prod_sop | MIGRATED (19) | |
| Mst_MSSOP | ERP | 8 | prod_sop | MIGRATED | MS plant SOPs merged |
| Mst_SOPRawMaterials | ERP | 19 | prod_sop_raw_material | MODEL EXISTS | SOP-to-RM linkage |
| Mst_SOPSampleTest | ERP | 124 | prod_batch_sample_test | MODEL EXISTS | SOP testing requirements |
| Mst_RawMaterial | ERP | 717 | inv_stock_item (partial) | PARTIAL | 717 items in inv_stock_item but RM-specific fields (tech_name, QC_required, min_stock) not mapped |
| MST_FPCode | rmcpl | 791 | prod_fp_code | MODEL EXISTS (0 rows) | Finished product codes |
| MST_ProductSpecStepI | rmcpl | 790 | prod_product_spec | MODEL EXISTS | |
| MST_ProductSpecStepII | rmcpl | 5,589 | prod_product_spec_detail | MODEL EXISTS | |
| MST_ProductSpecStepII_Instruction | rmcpl | 53 | (part of spec detail) | NEEDS MAPPING | |
| MST_BatchNoI | ERP | 11,243 | (batch number series) | NO TABLE | Batch number generation rules |
| MST_BatchNoI | rmcpl | 28,123 | (batch number series) | NO TABLE | More complete version |
| MST_BatchNoII | rmcpl | 297,174 | (batch spec results) | NO TABLE | Massive. Contains all batch QC results |
| t_ProductRecipe_audit | ERP | 728 | audit_log | PARTIAL | Recipe change history |
| t_ProductRecipeItems_audit | ERP | 3,422 | audit_log | PARTIAL | Ingredient change history |

---

## 5. OPERATIONS

| Legacy Table | DB | Rows | ARECHS Table | Status | Notes |
|---|---|---|---|---|---|
| Rmcpl_Dispatch_Advice | rmcpl | 69,432 | ops_dispatch_advice | **MIGRATED (69,432)** | **100% migrated 2026-04-15** |
| RMCPL_INVOICE / INVOICE | rmcpl | ~47,467 | ops_invoice | MIGRATED (5,011) | Only 10% migrated |
| Rmcpl_DispatchedDA | rmcpl | 80,355 | (part of ops_dispatch_advice) | PARTIAL | Dispatched DA status |
| Rmcpl_DispatchedDA_BatchDETAILS | rmcpl | 85,431 | ops_da_line_item | MODEL EXISTS (0 rows) | **CRITICAL**: Which batches went in which DA |
| Rmcpl_DispatchApr_Factory | rmcpl | 69,201 | ops_da_factory_approval | MODEL EXISTS | |
| t_DADispatchDetails | rmcpl | 9,198 | ops_da_dispatch_detail | MODEL EXISTS | |
| t_DAFactoryApproval | rmcpl | 9,260 | ops_da_factory_approval | MODEL EXISTS | |
| t_DADocuments | rmcpl | 18,249 | ops_da_document | MODEL EXISTS | |
| TransporterDetails | rmcpl | 1,147 | ops_transport_log | MODEL EXISTS | |
| Transporter_Master | rmcpl | 326 | transporter | MIGRATED (39) | Only 12% migrated |
| t_GatePassCounter | rmcpl | 2,104 | ops_gate_pass | MODEL EXISTS | |
| t_SheduleDA | rmcpl | 22 | ops_dispatch_schedule | MODEL EXISTS | |
| RMCPL_DISPATCHMATERIAL_STATUS | rmcpl | 75,202 | (no direct table) | NO TABLE | Material dispatch status tracking |
| t_InformCustomerDispatch | rmcpl | 4,273 | (no direct table) | NO TABLE | Customer dispatch notification log |
| t_DispatchFollowup | rmcpl | 16,080 | (no direct table) | NO TABLE | Dispatch follow-up actions |

---

## 6. FINANCE

| Legacy Table | DB | Rows | ARECHS Table | Status | Notes |
|---|---|---|---|---|---|
| (Tally vouchers) | Tally XML | ~96 | fin_voucher | MIGRATED (3) | Tally coverage is thin |
| RMCPL_EMP_EXPENSE | rmcpl | 16,082 | fin_expense_request | MODEL EXISTS (0 rows) | Employee expense claims. Cols: DA, HEXP, CON, COMM, POST, OTHER, TOTALEXP |
| RMCPL_EXP_APPROVAL | rmcpl | 69 | (part of expense workflow) | NEEDS MAPPING | Expense approval records |
| RMCPL_EXP_MODE | rmcpl | 30,927 | fin_expense_line_item | MODEL EXISTS | Expense mode/line items |
| Mst_CostCategorys | ERP | 62 | fin_expense_head | MODEL EXISTS | Expense categories |
| Mst_COASign | ERP | 1 | fin_account_group_head | MODEL EXISTS | Chart of accounts |
| BudgetMaster | rmcpl | 1 | fin_budget | MODEL EXISTS | |
| RMCPL_NewBudget | rmcpl | 9,264 | fin_budget_line | MODEL EXISTS | Budget line items |
| Tally (reconciliation) | rmcpl | 5,379 | tally_link | MODEL EXISTS | Legacy Tally reconciliation data |
| TallyReconciliationData | rmcpl | 803 | tally_link | MODEL EXISTS | |

---

## 7. HR

| Legacy Table | DB | Rows | ARECHS Table | Status | Notes |
|---|---|---|---|---|---|
| RMCPL_EMP_MASTER | rmcpl | 163 | hr_employee | MIGRATED (296) | Combined with ERP.Mst_Employees |
| Mst_Employees | ERP | 184 | hr_employee | MIGRATED | |
| SmartOfficedb.Employees | SmartOfficedb | 2,837 | (historical ref only) | DO NOT USE FOR HEADCOUNT | Biometric DB includes ex-employees |
| SmartOfficedb.DeviceLogs_* | SmartOfficedb | ~915K | hr_attendance | MODEL EXISTS (0 rows) | Partitioned by month/year. Needs batch migration |
| RMCPL_LEAVE_APPLICATION | rmcpl | 24 | hr_leave_request | MODEL EXISTS | Small but important for leave balance |
| RMCPL_LEAVE | rmcpl | 24 | hr_leave_balance | MODEL EXISTS | |
| Mst_Allowance | ERP | 14 | hr_salary_head | MODEL EXISTS | |
| Mst_LeaveConfig | ERP | 9 | hr_leave_type | MODEL EXISTS | |
| t_LeaveDetails | ERP | 50 | hr_leave_request | MODEL EXISTS | |
| t_PaySlip | ERP | 677 | hr_payslip | MODEL EXISTS | |
| t_Holidays | ERP | 8 | hr_holiday | MODEL EXISTS | |
| SmartOfficedb.LeaveTypes | SmartOfficedb | 5 | hr_leave_type | MODEL EXISTS | |
| SmartOfficedb.Shifts | SmartOfficedb | 40 | (no direct table) | LOW PRIORITY | |
| SmartOfficedb.PRoll_SalaryHeads | SmartOfficedb | 25 | hr_salary_head | MODEL EXISTS | Payroll salary head definitions |
| t_Evaluation | ERP | 9 | hr_evaluation | MODEL EXISTS | |
| t_TourPlanDetails | ERP | 71 | hr_travel_request | MODEL EXISTS | |

---

## 8. INVENTORY

| Legacy Table | DB | Rows | ARECHS Table | Status | Notes |
|---|---|---|---|---|---|
| (Tally stock items) | Tally API | - | inv_stock_item | MIGRATED (717) | Via Tally bridge |
| (Tally godowns) | Tally API | - | inv_godown | MODEL EXISTS | |
| t_InwardMail | ERP | 50,725 | inv_inward | MODEL EXISTS (0 rows) | Goods inward register. Large table |
| t_InwardBatch | ERP | 34 | inv_inward_batch | MODEL EXISTS | |
| Mst_IndentTypes | ERP | 156 | inv_indent_type | MODEL EXISTS | |
| Mst_Assets | ERP | 90 | inv_equipment | MODEL EXISTS | |
| Mst_AssetTransferLog | ERP | 34 | inv_asset | MODEL EXISTS | Equipment assignment history |
| Mst_Spares | ERP | 5 | (no table) | LOW PRIORITY | |
| Mst_Stationary | ERP | 6 | (no table) | LOW PRIORITY | |
| t_StoresRequisition | ERP | 7,895 | (no table) | NEEDS MAPPING | Store requisition history |
| t_StoresRequisitionLot | ERP | 11,154 | (no table) | NEEDS MAPPING | Lot details |
| Mst_RawMaterialBatch | ERP | 15,094 | (enriches prod_batch) | NEEDS MAPPING | RM batch numbers |
| Mst_RawMaterialBatchSpec | ERP | 181,688 | qc_batch_test_result | MODEL EXISTS | **MASSIVE**: All RM QC test results |

---

## 9. QUALITY

| Legacy Table | DB | Rows | ARECHS Table | Status | Notes |
|---|---|---|---|---|---|
| MST_Parameter | ERP | 10 | qc_parameter | MIGRATED (362) | ARECHS has more from rmcpl.MST_Parameter (464) |
| Mst_RawMaterialSpec | ERP | 361 | qc_raw_material_spec | MODEL EXISTS | |
| Mst_RawMaterialSpecParameters | ERP | 2,124 | qc_raw_material_spec_detail | MODEL EXISTS | |
| Mst_RawMaterialSpecParameters_Log | ERP | 7,262 | audit_log | PARTIAL | Parameter change audit |
| Mst_SpecialInstruction | ERP | 29 | qc_special_instruction | MODEL EXISTS | |
| Mst_Projects | ERP | 89 | qc_rd_project | MODEL EXISTS | R&D projects |
| t_RDProjects + t_RDProjectComments | ERP | 91 + 276 | qc_rd_project + qc_rd_project_comment | MODEL EXISTS | |
| t_CustComplaints | ERP | 26 | qc_customer_complaint | MIGRATED | |
| t_NatureOfComplaints | ERP | 5 | qc_nature_of_complaint | MODEL EXISTS | |
| t_ProductSpecification | ERP | 4 | (maps to prod_product_spec) | PARTIAL | Finished product specs |
| QA_Verification | rmcpl | 988 | (no direct table) | NEEDS MAPPING | QA verification records |
| QCSampleCollection | ERP | 686 | (no direct table) | NEEDS MAPPING | Sample collection for QC |

---

## 10. TRADE / IMPORT-EXPORT

| Legacy Table | DB | Rows | ARECHS Table | Status | Notes |
|---|---|---|---|---|---|
| t_ImportContractRequests | ERP | 8 | trade_import_shipment | MODEL EXISTS | |
| t_ImportDraftLC | ERP | 4 | trade_lc | MODEL EXISTS | |
| t_ImportLCApproval | ERP | 4 | (part of trade_lc workflow) | NEEDS MAPPING | |
| t_ImportMaterialMst | ERP | 63 | (reference data) | NEEDS MAPPING | Import material catalog |
| t_ImportSupplierMst | ERP | 41 | (reference data) | NEEDS MAPPING | Import supplier catalog |
| t_ImportDocuments | ERP | 3 | trade_customs_doc | MODEL EXISTS | |
| Mst_CustomDutyClearingMachanism | ERP | 4 | trade_customs_doc | MODEL EXISTS | |
| All other t_Import* tables | ERP | 1-2 each | (various trade tables) | LOW DATA | Very few records each |

---

## 11. TABLES TO IGNORE (backups, logs, temp, system)

These tables exist in legacy but should NOT be migrated:

### rmcpl (55+ ignorable)
- `INVOICE04022025`, `INVOICE17022025`, `Invoice_09052025`, etc. (point-in-time invoice backups)
- `INVOICEBack`, `INVOICE2_WronglyUpdated`, `INVWITHCONDTIIONBK` (error recovery backups)
- `Rmcpl_Dispatch_Advice17042024`, `Rmcpl_Dispatch_Advice18042024` (DA snapshots)
- `Rmcpl_DispatchedDA_19032023` (old DA snapshot)
- `MST_BatchNoI17012024`, `MST_BatchNoII7012024` (batch number snapshots)
- `RMCPL_EMP_MASTER_BeforeDel`, `RMCPL_EMP_MASTER22092024`, `RMCPL_EMP_MASTER23092024` (employee snapshots)
- `Log_Rmcpl_*` (audit log tables)
- `RMCPL_ERPLOGIN_DATA` (313K login sessions)
- `RMCPL_CHANGE_PSWD`, `RMCPL_CHANGE_ADMINPSWD` (password change logs)
- `salesreprotsheet`, `Sheet1$`, `OSData` (Excel imports / temp)

### ERP (40+ ignorable)
- `BK_*`, `BKPO_*` (PO backups)
- `ProcurementBackup` (procurement backup)
- `VendorMst_Backup_AllData$` (vendor backup)
- `t_DADelete*` (deleted DA logs)
- `t_IndentItemsOrder_Back*` (indent backup)
- `t_ProductRecipeItems_Back` (recipe backup)
- `Config_table`, `dtproperties` (system config)
- `t_Menus`, `t_MainMenus`, `t_SubMenus` (UI menu config)
- `t_users` (only 7, app-level users)
- `t_XMLStocks` (XML stock snapshots)
- `AppLogs` (app logs)

### SmartOfficedb (347+ ignorable)
- Most tables are payroll config (`PRoll_*`), system config, permissions
- Keep ONLY: `Employees`, `DeviceLogs_*_*`, `Departments`, `Designations`, `Shifts`, `LeaveTypes`

---

## MIGRATION PRIORITY MATRIX

### Tier 1: High Impact, Already Have Models (write migration script only)

| # | Migration | Source | Target | Rows | Effort |
|---|---|---|---|---|---|
| 1 | DA batch details | rmcpl.Rmcpl_DispatchedDA_BatchDETAILS | ops_da_line_item | 85K | Medium |
| 2 | ~~Remaining DAs~~ | ~~rmcpl.Rmcpl_Dispatch_Advice~~ | ~~ops_dispatch_advice~~ | ~~64K delta~~ | **DONE** |
| 3 | Remaining invoices | rmcpl.INVOICE | ops_invoice | 42K delta | Medium |
| 4 | Remaining batches | ERP.t_Productions | prod_batch | 27K delta | Medium |
| 5 | Daily activity full load | rmcpl.RMCPL_DAILY_ACTIVITY | sales_daily_activity | 140K delta | Medium |
| 6 | Tour plans | rmcpl.RMCPL_TOUR_PLAN | sales_tour_plan | 83K | Medium |
| 7 | Attendance logs | SmartOfficedb.DeviceLogs_* | hr_attendance | 915K | Large |
| 8 | Employee expenses | rmcpl.RMCPL_EMP_EXPENSE | fin_expense_request | 16K | Medium |
| 9 | Inward register | ERP.t_InwardMail | inv_inward | 50K | Medium |
| 10 | ~~FP codes~~ | ~~rmcpl.MST_FPCode~~ | ~~prod_fp_code~~ | ~~791~~ | **DONE** |
| 11 | Product specs | rmcpl.MST_ProductSpecStepI + II | prod_product_spec + detail | 6K | Small |
| 12 | Indents + items | ERP.t_Indents + t_IndentItemsOrder | proc_indent + proc_indent_item | 57K | Medium |

### Tier 2: Master Data (small, enables reporting)

| # | Migration | Source | Target | Rows | Effort |
|---|---|---|---|---|---|
| 13 | Geo (countries/states/districts) | ERP | country/state/district | 1K | Small |
| 14 | ~~Designations~~ | ~~ERP.Mst_Designations~~ | ~~adm_designation~~ | ~~106~~ | **DONE** (prior) |
| 15 | ~~Grades~~ | ~~ERP.Mst_Grades~~ | ~~adm_grade~~ | ~~8~~ | **DONE** |
| 16 | ~~Divisions~~ | ~~rmcpl.RMCPL_DIVISION_MASTER~~ | ~~adm_division~~ | ~~30~~ | **DONE** (prior) |
| 17 | ~~Industries~~ | ~~rmcpl.RMCPL_INDUSTRY_MASTER~~ | ~~adm_industry~~ | ~~12~~ | **DONE** (prior) |
| 18 | ~~Areas~~ | ~~rmcpl.RMCPL_AREA_MASTER~~ | ~~adm_area~~ | ~~132~~ | **DONE** (prior) |
| 19 | ~~Reactors~~ | ~~ERP.Mst_Reactors + Mst_MSReactors~~ | ~~prod_reactor~~ | ~~7~~ | **DONE** (prior) |
| 20 | SOP raw materials | ERP.Mst_SOPRawMaterials | prod_sop_raw_material | 19 | Small |
| 21 | ~~Special instructions~~ | ~~ERP.Mst_SpecialInstruction~~ | ~~qc_special_instruction~~ | ~~29~~ | **DONE** (prior) |
| 22 | ~~R&D projects~~ | ~~ERP.Mst_Projects~~ | ~~qc_rd_project~~ | ~~89~~ | **DONE** |
| 23 | ~~Nature of complaints~~ | ~~ERP.t_NatureOfComplaints~~ | ~~qc_nature_of_complaint~~ | ~~5~~ | **DONE** |
| 24 | ~~Indent types~~ | ~~ERP.Mst_IndentTypes~~ | ~~inv_indent_type~~ | ~~156~~ | **DONE** |
| 25 | ~~Transporters (delta)~~ | ~~rmcpl.Transporter_Master~~ | ~~transporter~~ | ~~318 new~~ | **DONE** |
| 26 | Customer bank details | ERP.Mst_CustomerMoreBankDetails | sales_customer_bank | 41 | Small |
| 27 | Emp-cust allocation | ERP.Mst_EmpCustAllocations | sales_emp_cust_allocation | 74 | Small |
| 28 | RM specs | ERP.Mst_RawMaterialSpec + Parameters | qc_raw_material_spec + detail | 2.5K | Small |
| 29 | Salary heads | ERP.Mst_Allowance | hr_salary_head | 14 | Small |
| 30 | Leave types | ERP.Mst_LeaveConfig | hr_leave_type | 9 | Small |
| 31 | Holidays | ERP.t_Holidays | hr_holiday | 8 | Small |

### Tier 3: Needs New Tables (Alembic migration + model + script)

| # | New Table | Source | Rows | Impact |
|---|---|---|---|---|
| 32 | adm_cost_center | ERP.Mst_CostCenter | 70 | HIGH: enables cost allocation |
| 33 | adm_cost_department | ERP.Mst_CostDepartment | 23 | HIGH: links to cost center |
| 34 | adm_payment_terms | ERP.Mst_PaymentTerms | 7 | MEDIUM: PO/invoice reference |
| 35 | adm_inco_terms | ERP.Mst_INCOTerms | 2 | MEDIUM: trade module |
| 36 | adm_uom | ERP.Mst_IndentUOM | 68 | HIGH: referenced by indents, POs, recipes |
| 37 | sales_budget_target | rmcpl.RMCPL_Budgeted_Sales + Details | 2.5K | MEDIUM: performance tracking |

---

## TOTAL ROWS IN LEGACY vs ARECHS (updated 2026-04-15)

| Category | Legacy Rows | ARECHS Rows | Coverage | Notes |
|---|---|---|---|---|
| Dispatch Advice | 69,432 | **69,432** | **100%** | Fully migrated 2026-04-15 |
| Invoices | 47,467 | 5,011 | 11% | Delta migration pending |
| Production Batches | 32,325 | 5,004 | 15% | Delta migration pending |
| Daily Activity | 141,762 | 2,000 | 1.4% | Delta migration pending |
| Tour Plans | 83,314 | **83,314** | **100%** | Fully migrated 2026-04-15 |
| Attendance | ~915,000 | 0 | 0% | Pending |
| Employee Expenses | 16,082 | 0 | 0% | Pending |
| Inward Register | 50,725 | 0 | 0% | Pending |
| DA Batch Details | 85,431 | 0 | 0% | Pending (ops_da_line_item) |
| Sample Requisitions | 20,228 | 0 | 0% | Pending |
| QC Batch Results | 181,688 | 0 | 0% | Pending |
| FP Codes | 791 | **791** | **100%** | Migrated 2026-04-15 |
| Indent Types | 156 | **156** | **100%** | Migrated 2026-04-15 |
| R&D Projects | 89 | **89** | **100%** | Migrated 2026-04-15 |
| Transporters | 326 | **357** | **100%** | Delta migrated 2026-04-15 |
| **Grand Total Key Data** | **~1,643,454** | **~171,854** | **~10.5%** | Up from ~1% before this session |

### ARECHS Populated Tables Summary (33 tables with data)

| Table | Rows | Source |
|---|---|---|
| ops_dispatch_advice | 69,432 | rmcpl.Rmcpl_Dispatch_Advice |
| sales_contact | 11,464 | Multi-source dedup (Old ERP + New ERP + MPS + ContactSwift) |
| ops_invoice | 5,011 | rmcpl.INVOICE |
| prod_batch | 5,004 | ERP.t_Productions |
| proc_vendor | 4,118 | ERP.t_VendorMst + Mst_Supplier |
| sales_daily_activity | 2,000 | rmcpl.RMCPL_DAILY_ACTIVITY |
| proc_bill_approval | 1,866 | ERP.t_BillApproval |
| proc_grn | 1,318 | ERP.t_GoodsAndServicesReceipt |
| proc_purchase_order | 951 | ERP.t_Procurement |
| prod_fp_code | 791 | rmcpl.MST_FPCode |
| inv_stock_item | 717 | Tally bridge API |
| prod_recipe | 563 | ERP.t_ProductRecipe |
| qc_parameter | 362 | ERP.MST_Parameter + rmcpl.MST_Parameter |
| transporter | 357 | rmcpl.Transporter_Master |
| hr_employee | 296 | rmcpl.RMCPL_EMP_MASTER + ERP.Mst_Employees |
| state | 251 | ERP.Mst_States |
| inv_indent_type | 156 | ERP.Mst_IndentTypes |
| adm_area | 132 | rmcpl.RMCPL_AREA_MASTER |
| adm_designation | 125 | ERP.Mst_Designations |
| qc_rd_project | 89 | ERP.Mst_Projects |
| adm_region | 80 | rmcpl.RMCPL_REGION_MASTER |
| district | 72 | ERP.Mst_Districts |
| adm_department | 32 | ERP.Mst_Department |
| adm_division | 30 | rmcpl.RMCPL_DIVISION_MASTER |
| qc_special_instruction | 29 | ERP.Mst_SpecialInstruction |
| prod_sop | 19 | ERP.Mst_SOP + Mst_MSSOP |
| tally_xml_export | 18 | Tally XML exports |
| adm_industry | 12 | rmcpl.RMCPL_INDUSTRY_MASTER |
| country | 10 | ERP.Mst_Countries (partial) |
| prod_reactor | 8 | ERP.Mst_Reactors + Mst_MSReactors |
| adm_grade | 8 | ERP.Mst_Grades |
| qc_nature_of_complaint | 5 | ERP.t_NatureOfComplaints |
