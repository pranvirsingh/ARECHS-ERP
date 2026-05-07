from app.core.models.base import Base
from app.core.models.org import OrgNode
from app.core.models.user import User, UserOrgAccess
from app.core.models.role import Role, Permission, RolePermission, UserRole
from app.core.models.approval import (
    ApprovalChainConfig,
    ApprovalStep,
    ApprovalInstance,
    ApprovalAction,
)
from app.core.models.notification import Notification
from app.core.models.audit import AuditLog
from app.core.models.tally import TallyCompanyMap
from app.core.models.integration_status import ModuleIntegrationStatus
from app.core.models.geo import Country, State, District, City
from app.core.models.error_log import ErrorLog
from app.core.models.automation import AutomationRule  # noqa: F401
from app.core.models.transporter import Transporter, TransporterBranch  # noqa: F401
from app.core.models.tally_xml import TallyXmlExport, TallyLink  # noqa: F401

# Phase 1: Module models (imported for Alembic discovery)
from app.modules.operations.models import (  # noqa: F401
    DispatchAdvice, DALineItem, DAFactoryApproval, DADispatchDetail,
    DispatchSchedule, OpsInvoice, TransportLog, GatePass, DADocument,
)
from app.modules.production.models import (  # noqa: F401
    Reactor, SOP, SOPRawMaterial, Batch, BatchRawMaterial,
    BatchTimeCycle, Recipe, RecipeItem, ProductionHistory,
    FinishedProductCode, ProductSpec, ProductSpecDetail,
    BatchRawMaterialParam, BatchSampleTest, MSBatchDetail,
    RequisitionSlip, RequisitionSlipItem,
    MaterialIssue, MaterialIssueItem,
    RMIssueVoucher,
)
from app.modules.procurement.models import (  # noqa: F401
    Indent, PurchaseOrder, POItem, Vendor, GoodsReceiptNote, CostSheet, VendorRating,
    IndentItem, GRNItem, GRNItemLot,
    QualityInspection, QualityInspectionItem,
    GoodsAcceptance, GoodsAcceptanceItem,
    RejectedMaterialReturn, RejectedReturnItem,
    BillApproval, PaymentApproval, MDChequeApproval,
    ChequeHandover, EntryReleasePayment,
    FreightApproval, SupplierFollowUp, ProcurementHelpTicket,
)

# Phase 2: Trade, Quality, Inventory models (imported for Alembic discovery)
from app.modules.trade.models import (  # noqa: F401
    TradeImportShipment, TradeImportShipmentDetail, TradeExportShipment,
    TradeLc, TradeHtsClassification, TradeCustomsDoc,
    TradeForexRate, TradeLandedCost,
    TradeExportInvoice, TradeExportInvoiceItem,
)
from app.modules.quality.models import (  # noqa: F401
    QcParameter, QcSpecification, QcSpecificationParameter,
    QcBatchTest, QcBatchTestResult, QcCoa,
    QcNonConformance, QcCapa, QcCustomerComplaint, QcComplaintComment,
    QcPdsMsds, QcRdProject, QcRdProjectComment, QcVendorRating,
    QcSpecialInstruction, QcNatureOfComplaint, QcRawMaterialSpec, QcRawMaterialSpecDetail,
)
from app.modules.inventory.models import (  # noqa: F401
    InvStockItem, InvGodown, InvGodownStock, InvStockTransfer,
    InvStockAlert, InvEquipment, InvAsset,
    InvInward, InvInwardBatch, InvIndentType,
)

# Phase 3: Sales models (imported for Alembic discovery)
from app.modules.sales.models import (  # noqa: F401
    SalesContact, SalesDistributor, SalesLead, SalesEnquiry,
    SalesFollowUp, SalesActivity, SalesPipelineStage, SalesDeal,
    SalesMatch, SalesCoverageMap, SalesCustomerComplaint,
    SalesQuotation, SalesQuotationItem, SalesTourPlan, SalesTourPlanLog,
    SalesDailyActivity, SalesCustomerBank, SalesEmpCustAllocation,
)

# Phase 3: Outreach models (imported for Alembic discovery)
from app.modules.outreach.models import (  # noqa: F401
    OutEmailAccount, OutTemplate, OutCampaign, OutCampaignVariant,
    OutFollowupRule, OutSequence, OutSequenceStep, OutSequenceEnrollment,
    OutSendLog, OutReply, OutWhatsAppSession, OutWhatsAppMessage,
    OutEnrichmentLog, OutConference, OutExhibitor, OutWarmupEmail,
    OutDomainEmailPattern, OutCanaryProbe, OutApifyRun,
    OutMillionVerifierAudit, OutRecipient,
)

# Phase 4: Reporting, Admin (full), Document Store models (imported for Alembic discovery)
from app.modules.reporting.models import (  # noqa: F401
    RptSavedReport, RptScheduledReport, RptDashboardConfig, RptTextToSqlLog,
)
from app.modules.admin.models import (  # noqa: F401
    AdmRegion, AdmTerritory, AdmArea, AdmDesignation, AdmDepartment,
    AdmDivision, AdmIndustry, AdmLocation, AdmGrade,
    AdmBulkUploadLog, AdmTask, AdmTaskChecklist, AdmTaskTimeLog, AdmNotice,
)
from app.modules.docstore.models import (  # noqa: F401
    DocFile, DocTag, DocAuditLog, doc_file_tags,
)
from app.modules.samples.models import SampleRequisition  # noqa: F401
from app.modules.tally_sync.models import TallySyncState, TallyVoucherReview  # noqa: F401

# Phase 4: HR extended models (imported for Alembic discovery)
from app.modules.hr.models import (  # noqa: F401
    HrEmployee, HrAttendanceStatus, HrAttendance, HrLeaveType,
    HrDesignationLeaveQuota, HrLeaveRequest, HrLeaveBalance,
    HrHoliday, HrWeeklyOff, HrSalaryHead, HrEmployeeSalaryHead,
    HrPayrollRun, HrPayslip, HrLoan, HrLoanRepayment,
    HrHiringRequest, HrHiringRequestHistory, HrJobInterview,
    HrInterviewRound, HrEvaluation, HrResignation,
    HrTravelRequest, HrTravelPlan, HrTravelExpense,
    HrComplaint, HrComplaintAction, HrEmployeeChecklist,
)

# Phase 4: Finance extended models (imported for Alembic discovery)
from app.modules.finance.models import (  # noqa: F401
    FinAccountGroupHead, FinExpenseHead, FinBudget, FinBudgetLine,
    FinExpenseRequest, FinExpenseLineItem, FinTallySnapshot,
    FinVoucher, FinVoucherLine, FinFinancialYear,
    FinRevenueForecast, FinRevenueForecastLine,
)

# Market Map models (imported for Alembic discovery)
from app.modules.market.models import (  # noqa: F401
    MarketChemistryFamily, MarketChemistryMolecule,
    MarketCompany, MarketFacility, MarketBusinessUnit, MarketLicense,
    MarketChemistryEdge, MarketEvidence,
    MarketRepCandidate, MarketRepCompanyLink, MarketRepOutreach,
    MarketSourceRun, MarketCandidate, MarketCoverageSnapshot,
    MarketCosmeticProduct,
)

__all__ = [
    "Base",
    "OrgNode",
    "User",
    "UserOrgAccess",
    "Role",
    "Permission",
    "RolePermission",
    "UserRole",
    "ApprovalChainConfig",
    "ApprovalStep",
    "ApprovalInstance",
    "ApprovalAction",
    "Notification",
    "AuditLog",
    "TallyCompanyMap",
    "ModuleIntegrationStatus",
    "Country",
    "State",
    "District",
    "City",
    "ErrorLog",
]
