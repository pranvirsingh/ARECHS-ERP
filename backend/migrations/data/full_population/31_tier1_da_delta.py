"""Tier 1a: Migrate remaining Dispatch Advice records (delta).

Source: rmcpl.Rmcpl_Dispatch_Advice (69K total, ~5K already loaded)
Target: ops_dispatch_advice

Only inserts rows where DispatchId is NOT already in ops_dispatch_advice.legacy_dispatch_id.
Uses the same column mapping as migrate_legacy.py but runs as a delta.

Batches commits every 500 rows for performance.
"""
import asyncio
import uuid
from datetime import date

from _common import fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, sd, sdate, ss, sbool, sint
from sqlalchemy import text

BATCH_SIZE = 500


async def run():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)

    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)
        org_id = orgs.get("RMCPL") or list(orgs.values())[0]

        # Get already-loaded legacy IDs
        r = await pg.execute(text(
            "SELECT legacy_dispatch_id FROM ops_dispatch_advice WHERE legacy_dispatch_id IS NOT NULL"
        ))
        existing_ids = {str(row[0]) for row in r.fetchall()}
        print(f"Already loaded: {len(existing_ids)} DAs")

        # Fetch ALL DAs from legacy (69K rows)
        print("Fetching all DAs from rmcpl.Rmcpl_Dispatch_Advice...")
        rows = fetch_legacy("rmcpl", """
            SELECT DispatchId, DispatchManualid, YearCode, DAType, InsertedDate,
                   DispatchForm, InvoiceType,
                   DispatchTo, DispatchToadd, DispatchToCity, DispatchToCountry, DispatchToPinCode,
                   InvoiceTo, invoiceToaddress, invoiceToCity, InvoiceToCountry, InvoiceToPincode,
                   TermsOfPayment, TermsofDelivery, BuyersReference, PODate,
                   OthersReference, DispatchThrough, Destination,
                   LRBASIS, DELIVERYBASIS, INSURANCE, Transport,
                   AgentCode, Commission, DealerCode, OtherCommission,
                   TotalValue, DueOn, DispatchByDate, DeliveryPeriod,
                   FactoryApproved, Verified,
                   DACancelStatus, DACancelRemark, DACancelDate,
                   Remarks, Remark2MKTG, RemarkAccount,
                   CFormRequired, IsScheduleEntered,
                   DAPreparedByCD
            FROM Rmcpl_Dispatch_Advice
            ORDER BY DispatchId
        """)
        print(f"Fetched {len(rows)} total DAs from legacy")

        # Filter to only new rows
        new_rows = [r for r in rows if str(int(r["DispatchId"])) not in existing_ids]
        print(f"Delta: {len(new_rows)} new DAs to insert")

        if not new_rows:
            print("Nothing to do.")
            await engine.dispose()
            return

        inserted = 0
        errors = 0
        for row in new_rows:
            dispatch_id = int(row["DispatchId"])
            da_number = f"DA-{dispatch_id}"
            dispatch_form = ss(row.get("DispatchForm"), 50) or ""

            # Determine status
            cancel_st = ss(row.get("DACancelStatus"), 30)
            if cancel_st and cancel_st.lower() in ("cancelled", "cancel", "yes"):
                status = "cancelled"
            elif sbool(row.get("FactoryApproved")):
                status = "approved"
            else:
                status = "draft"

            try:
                async with pg.begin_nested():
                    await pg.execute(text("""
                        INSERT INTO ops_dispatch_advice (
                            id, org_node_id, da_number, manual_id, year_code, da_type, da_date,
                            dispatch_form, invoice_type,
                            dispatch_to_customer_code, dispatch_to_name, dispatch_to_address,
                            dispatch_to_city, dispatch_to_country, dispatch_to_pincode,
                            invoice_to_customer_code, invoice_to_name, invoice_to_address,
                            invoice_to_city, invoice_to_country, invoice_to_pincode,
                            terms_of_payment, terms_of_delivery, buyers_reference, po_date,
                            others_reference, dispatch_through, destination,
                            lr_basis, delivery_basis, insurance, transport,
                            agent_code, agent_commission, dealer_code, other_commission,
                            total_value, due_on, dispatch_by_date, delivery_period,
                            status, factory_approved, verified,
                            cancel_status, cancel_remark, cancel_date,
                            remarks, remark_marketing, remark_account,
                            c_form_required, is_schedule_entered,
                            prepared_by_code, legacy_dispatch_id,
                            created_by, created_at
                        ) VALUES (
                            :id, :org, :da_num, :manual, :year, :datype, :dadate,
                            :dispform, :invtype,
                            :dtcode, :dtname, :dtaddr,
                            :dtcity, :dtcountry, :dtpin,
                            :itcode, :itname, :itaddr,
                            :itcity, :itcountry, :itpin,
                            :terms_pay, :terms_del, :buyers_ref, :po_date,
                            :others_ref, :disp_through, :dest,
                            :lr_basis, :del_basis, :insurance, :transport,
                            :agent, :agent_comm, :dealer, :other_comm,
                            :total, :due_on, :disp_by, :del_period,
                            :status, :fact_appr, :verified,
                            :cancel_st, :cancel_rem, :cancel_dt,
                            :remarks, :rem_mktg, :rem_acc,
                            :c_form, :is_sched,
                            :prep_by, :legacy_id,
                            :created_by, :created_at
                        )
                    """), {
                        "id": str(uuid.uuid4()), "org": org_id,
                        "da_num": da_number,
                        "manual": ss(row.get("DispatchManualid"), 50),
                        "year": ss(row.get("YearCode"), 20),
                        "datype": ss(row.get("DAType"), 50),
                        "dadate": sdate(row.get("InsertedDate")) or date.today(),
                        "dispform": dispatch_form,
                        "invtype": ss(row.get("InvoiceType"), 50),
                        "dtcode": ss(row.get("DispatchTo"), 50), "dtname": None,
                        "dtaddr": ss(row.get("DispatchToadd")),
                        "dtcity": ss(row.get("DispatchToCity"), 100),
                        "dtcountry": ss(row.get("DispatchToCountry"), 100),
                        "dtpin": ss(row.get("DispatchToPinCode"), 20),
                        "itcode": ss(row.get("InvoiceTo"), 50), "itname": None,
                        "itaddr": ss(row.get("invoiceToaddress")),
                        "itcity": ss(row.get("invoiceToCity"), 100),
                        "itcountry": ss(row.get("InvoiceToCountry"), 100),
                        "itpin": ss(row.get("InvoiceToPincode"), 20),
                        "terms_pay": ss(row.get("TermsOfPayment"), 255),
                        "terms_del": ss(row.get("TermsofDelivery"), 255),
                        "buyers_ref": ss(row.get("BuyersReference"), 255),
                        "po_date": sdate(row.get("PODate")),
                        "others_ref": ss(row.get("OthersReference"), 255),
                        "disp_through": ss(row.get("DispatchThrough"), 255),
                        "dest": ss(row.get("Destination"), 255),
                        "lr_basis": ss(row.get("LRBASIS"), 100),
                        "del_basis": ss(row.get("DELIVERYBASIS"), 100),
                        "insurance": ss(row.get("INSURANCE"), 100),
                        "transport": ss(row.get("Transport"), 255),
                        "agent": ss(row.get("AgentCode"), 50),
                        "agent_comm": sd(row.get("Commission")),
                        "dealer": ss(row.get("DealerCode"), 50),
                        "other_comm": sd(row.get("OtherCommission")),
                        "total": sd(row.get("TotalValue")),
                        "due_on": sdate(row.get("DueOn")),
                        "disp_by": sdate(row.get("DispatchByDate")),
                        "del_period": ss(row.get("DeliveryPeriod"), 100),
                        "status": status,
                        "fact_appr": sbool(row.get("FactoryApproved")),
                        "verified": sbool(row.get("Verified")),
                        "cancel_st": cancel_st,
                        "cancel_rem": ss(row.get("DACancelRemark")),
                        "cancel_dt": row.get("DACancelDate"),
                        "remarks": ss(row.get("Remarks")),
                        "rem_mktg": ss(row.get("Remark2MKTG")),
                        "rem_acc": ss(row.get("RemarkAccount")),
                        "c_form": sbool(row.get("CFormRequired")),
                        "is_sched": sbool(row.get("IsScheduleEntered")),
                        "prep_by": ss(row.get("DAPreparedByCD"), 50),
                        "legacy_id": dispatch_id,
                        "created_by": admin_id,
                        "created_at": row.get("InsertedDate"),
                    })
                inserted += 1
                if inserted % BATCH_SIZE == 0:
                    await pg.commit()
                    print(f"  ... {inserted}/{len(new_rows)} inserted ({errors} errors)")
            except Exception as e:
                errors += 1
                if errors <= 5:
                    print(f"  ERR DA {dispatch_id}: {e}")

        await pg.commit()
        print(f"\nDone: {inserted} inserted, {errors} errors, {len(existing_ids)} pre-existing")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
