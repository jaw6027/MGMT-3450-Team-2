import {DatabaseSync} from 'node:sqlite';

// Open the team's source of truth read-only for each snapshot; never seed or mutate it.
export function customerSnapshot(path) {
  const db = new DatabaseSync(path, {readOnly:true});
  try {
    db.exec('BEGIN');
    const companies = db.prepare(`SELECT c.company_id,c.company_name,c.city,c.state,
      c.potential_cnc_work,c.verification_status,c.lifecycle_status,c.is_simulated,
      p.stage,p.owner,p.next_action,p.next_action_date,p.buyer_verified,
      p.cnc_outsourcing_confirmed,p.capability_fit_confirmed,
      COALESCE(p.is_simulated,0) AS pipeline_simulated
      FROM companies c LEFT JOIN sales_pipeline p USING(company_id)
      ORDER BY c.company_name`).all();
    const rfqs = db.prepare(`SELECT r.rfq_id,o.company_id,r.technical_review_status,
      MAX(r.is_simulated,o.is_simulated) AS is_simulated
      FROM rfqs r JOIN opportunities o USING(opportunity_id)`).all();
    const quotes = db.prepare(`SELECT q.quote_id,o.company_id,q.status,
      MAX(q.is_simulated,r.is_simulated,o.is_simulated) AS is_simulated
      FROM quotes q JOIN rfqs r USING(rfq_id) JOIN opportunities o USING(opportunity_id)`).all();
    const orders = db.prepare(`SELECT s.order_id,o.company_id,s.status,s.order_type,s.currency,s.revenue,
      MAX(s.is_simulated,q.is_simulated,r.is_simulated,o.is_simulated) AS is_simulated
      FROM orders s JOIN quotes q USING(quote_id) JOIN rfqs r USING(rfq_id)
      JOIN opportunities o USING(opportunity_id)`).all();
    const followups = db.prepare(`SELECT company_id,due_date,task,status,is_simulated FROM follow_ups`).all();
    db.exec('COMMIT');
    return {companies,rfqs,quotes,orders,followups,readAt:new Date().toISOString()};
  } finally {db.close();}
}

