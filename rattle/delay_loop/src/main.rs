//! Delay loop. Same CSV path as the Python kit.
//!
//! Args: hubs.csv shipments.csv [--counts]
//! Delay when actual_hours - eta_hours > 0.
//!
//! Host rustc build of the Rattle dialect program.

use std::collections::HashMap;
use std::env;
use std::fs;
use std::io::{self, Write};

struct Hub {
    hub_id: String,
    name: String,
    city: String,
    dwell_limit: i32,
}

struct ReeferLimit {
    min_c: i32,
    max_c: i32,
}

struct UnknownHub {
    shipment_id: String,
    raw_hub: String,
    cargo: String,
}

struct Eval {
    shipment_id: String,
    hub_id: String,
    cargo: String,
    origin: String,
    dest: String,
    via: String,
    status: String,
    has_reefer: bool,
    has_carbon: bool,
    lane_util_pct: i32,
    priority: i32,
    sla_breach: bool,
    cargo_sla_breach: bool,
    over_dwell: bool,
    missing_hop: bool,
    congested: bool,
    reefer_breach: bool,
    carbon_breach: bool,
}

fn split_csv(line: &str) -> Vec<&str> {
    line.split(',').collect()
}

fn read_lines(path: &str) -> Vec<String> {
    let text = fs::read_to_string(path).unwrap_or_else(|_| {
        eprintln!("cannot open {path}");
        std::process::exit(1);
    });
    text.lines()
        .map(|line| line.trim_end_matches('\r').to_string())
        .filter(|line| !line.is_empty())
        .collect()
}

fn parse_i32(s: &str) -> i32 {
    s.parse::<i32>().unwrap_or(0)
}

fn sibling_file(path: &str, name: &str) -> String {
    match path.rfind('/') {
        Some(i) => format!("{}{name}", &path[..=i]),
        None => name.to_string(),
    }
}

fn load_lanes(hubs_path: &str) -> HashMap<String, i32> {
    let mut lanes = HashMap::new();
    let path = sibling_file(hubs_path, "lanes.csv");
    if fs::read_to_string(&path).is_err() {
        return lanes;
    }
    for line in read_lines(&path).into_iter().skip(1) {
        let cols = split_csv(&line);
        if cols.len() < 3 {
            continue;
        }
        lanes.insert(format!("{}\t{}", cols[0], cols[1]), parse_i32(cols[2]));
    }
    lanes
}

fn load_keyed_csv(hubs_path: &str, name: &str) -> HashMap<String, i32> {
    let mut table = HashMap::new();
    let path = sibling_file(hubs_path, name);
    if fs::read_to_string(&path).is_err() {
        return table;
    }
    for line in read_lines(&path).into_iter().skip(1) {
        let cols = split_csv(&line);
        if cols.len() < 2 {
            continue;
        }
        table.insert(cols[0].to_string(), parse_i32(cols[1]));
    }
    table
}

fn load_reefer_limits(hubs_path: &str) -> HashMap<String, ReeferLimit> {
    let mut table = HashMap::new();
    let path = sibling_file(hubs_path, "reefer_limits.csv");
    if fs::read_to_string(&path).is_err() {
        return table;
    }
    for line in read_lines(&path).into_iter().skip(1) {
        let cols = split_csv(&line);
        if cols.len() < 3 {
            continue;
        }
        table.insert(
            cols[0].to_string(),
            ReeferLimit {
                min_c: parse_i32(cols[1]),
                max_c: parse_i32(cols[2]),
            },
        );
    }
    table
}

fn esc(value: &str) -> String {
    value.replace('\\', "\\\\").replace('"', "\\\"")
}

fn ttl_bool(value: bool) -> &'static str {
    if value { "true" } else { "false" }
}

fn csv_row_count(path: &str) -> usize {
    fs::read_to_string(path)
        .map(|text| {
            text.lines()
                .map(|line| line.trim_end_matches('\r'))
                .filter(|line| !line.is_empty())
                .count()
                .saturating_sub(1)
        })
        .unwrap_or(0)
}

fn render_schema(
    hub_lines: &[String],
    results: &[Eval],
    unknown: &[UnknownHub],
    hubs_path: &str,
) -> String {
    let origins = results.iter().filter(|item| !item.origin.is_empty()).count();
    let dests = results.iter().filter(|item| !item.dest.is_empty()).count();
    let vias = results.iter().filter(|item| !item.via.trim().is_empty()).count();
    let mut out = String::new();
    out.push_str(&format!(
        "class Hub instances={} properties=hub_id,name,city,dwell_limit_hours\n",
        hub_lines.len().saturating_sub(1)
    ));
    out.push_str(&format!(
        "class Shipment instances={} properties=shipment_id,hub_id,eta_hours,actual_hours,cargo,origin_hub,dest_hub,via_hub,dwell_hours,status,sla_breach,hop_count,missing_hop,over_dwell,cargo_sla_breach,congested,lane_util_pct,priority_score,reefer_c,reefer_breach,carbon_kg,carbon_breach\n",
        results.len()
    ));
    out.push_str(&format!(
        "class UnknownHub instances={} properties=shipment_id,raw_hub,cargo\n",
        unknown.len()
    ));
    out.push_str(&format!(
        "relation Shipment->Hub via hub_id count={}\nrelation Shipment->Hub via origin_hub count={origins}\nrelation Shipment->Hub via dest_hub count={dests}\nrelation Shipment->Hub via via_hub count={vias}\nrelation UnknownHub->Hub via raw_hub quarantined={}\n",
        results.len(),
        unknown.len()
    ));
    let rule_types = [
        ("Lane", "lanes.csv", "origin_hub,dest_hub,allowed_hours"),
        ("CargoRule", "cargo_sla.csv", "cargo,allowed_hours"),
        ("ReeferRule", "reefer_limits.csv", "cargo,min_c,max_c"),
        ("CarbonBudget", "carbon_budget.csv", "cargo,max_kg_co2"),
        ("HubCapacity", "hub_capacity.csv", "hub_id,max_open"),
    ];
    for (name, file, props) in rule_types {
        out.push_str(&format!(
            "type {name} instances={} properties={props}\n",
            csv_row_count(&sibling_file(hubs_path, file))
        ));
    }
    out
}

fn render_validate(
    hub_lines: &[String],
    ship_lines: &[String],
    results: &[Eval],
    unknown: &[UnknownHub],
    hubs: &HashMap<String, Hub>,
    lanes: &HashMap<String, i32>,
    cargo_sla: &HashMap<String, i32>,
    capacity: &HashMap<String, i32>,
    reefer_limits: &HashMap<String, ReeferLimit>,
    carbon_budget: &HashMap<String, i32>,
) -> (String, i32) {
    let mut hub_counts: HashMap<String, i32> = HashMap::new();
    for line in hub_lines.iter().skip(1) {
        let cols = split_csv(line);
        if cols.len() >= 3 {
            *hub_counts.entry(cols[0].to_string()).or_insert(0) += 1;
        }
    }
    let mut ship_counts: HashMap<String, i32> = HashMap::new();
    let mut negative = 0;
    for line in ship_lines.iter().skip(1) {
        let cols = split_csv(line);
        if cols.len() < 5 {
            continue;
        }
        *ship_counts.entry(cols[0].to_string()).or_insert(0) += 1;
        let eta = parse_i32(cols[2]);
        let actual = parse_i32(cols[3]);
        let dwell = if cols.len() > 8 && !cols[8].is_empty() { parse_i32(cols[8]) } else { 0 };
        if eta < 0 || actual < 0 || dwell < 0 {
            negative += 1;
        }
    }
    let dup = |counts: &HashMap<String, i32>| -> i32 {
        counts.values().filter(|c| **c > 1).map(|c| c - 1).sum()
    };
    let checks: Vec<(&str, i32, bool)> = vec![
        ("duplicate_hub_ids", dup(&hub_counts), dup(&hub_counts) > 0),
        ("duplicate_shipment_ids", dup(&ship_counts), dup(&ship_counts) > 0),
        ("unknown_hubs", unknown.len() as i32, false),
        ("missing_via_hub", results.iter().filter(|i| i.missing_hop).count() as i32, false),
        (
            "missing_lane_rule",
            results
                .iter()
                .filter(|i| !lanes.contains_key(&format!("{}\t{}", i.origin, i.dest)))
                .count() as i32,
            false,
        ),
        ("missing_cargo_rule", results.iter().filter(|i| !cargo_sla.contains_key(&i.cargo)).count() as i32, false),
        ("missing_capacity_rule", hubs.keys().filter(|id| !capacity.contains_key(*id)).count() as i32, false),
        (
            "missing_reefer_rule",
            results.iter().filter(|i| i.has_reefer && !reefer_limits.contains_key(&i.cargo)).count() as i32,
            false,
        ),
        (
            "missing_carbon_rule",
            results.iter().filter(|i| i.has_carbon && !carbon_budget.contains_key(&i.cargo)).count() as i32,
            false,
        ),
        ("negative_hours", negative, negative > 0),
    ];
    let mut failed = 0;
    let mut warned = 0;
    let mut out = String::new();
    for (name, count, bad) in checks {
        let status = if bad { failed += 1; "fail" } else if count > 0 { warned += 1; "warn" } else { "ok" };
        out.push_str(&format!("check {name} status={status} detail={count}\n"));
    }
    let overall = if failed > 0 { "fail" } else if warned > 0 { "warn" } else { "ok" };
    out.push_str(&format!("validate status={overall} fail={failed} warn={warned}\n"));
    (out, failed)
}

fn sorted_evals(results: &[Eval]) -> Vec<&Eval> {
    let mut ordered: Vec<&Eval> = results.iter().collect();
    ordered.sort_by(|a, b| a.shipment_id.cmp(&b.shipment_id));
    ordered
}

fn explain_line(item: &Eval) -> String {
    let pts = |hit: bool, weight: i32| if hit { weight } else { 0 };
    format!(
        "explain {} total={} delayed=+{} lane=+{} cargo=+{} over_dwell=+{} missing_hop=+{} congested=+{} reefer=+{} carbon=+{}",
        item.shipment_id,
        item.priority,
        pts(item.status == "delayed", 40),
        pts(item.sla_breach, 25),
        pts(item.cargo_sla_breach, 20),
        pts(item.over_dwell, 15),
        pts(item.missing_hop, 10),
        pts(item.congested, 5),
        pts(item.reefer_breach, 12),
        pts(item.carbon_breach, 8)
    )
}

fn render_explain(results: &[Eval], top_priority: &str) -> String {
    let ordered = sorted_evals(results);
    let mut out = String::new();
    for item in &ordered {
        out.push_str(&explain_line(item));
        out.push('\n');
    }
    let top_score = ordered
        .iter()
        .find(|item| item.shipment_id == top_priority)
        .map(|item| item.priority)
        .unwrap_or(0);
    out.push_str(&format!("explain top={top_priority} total={top_score}\n"));
    out
}

fn sorted_hub_ids(hubs: &HashMap<String, Hub>) -> Vec<String> {
    let mut ids: Vec<String> = hubs.keys().cloned().collect();
    ids.sort();
    ids
}

fn sorted_unknowns(unknown: &[UnknownHub]) -> Vec<&UnknownHub> {
    let mut ordered: Vec<&UnknownHub> = unknown.iter().collect();
    ordered.sort_by(|a, b| a.shipment_id.cmp(&b.shipment_id));
    ordered
}

fn render_jsonld(
    hubs: &HashMap<String, Hub>,
    results: &[Eval],
    unknown: &[UnknownHub],
) -> String {
    let mut nodes: Vec<String> = Vec::new();
    for hub_id in sorted_hub_ids(hubs) {
        let hub = hubs.get(&hub_id).unwrap();
        nodes.push(format!(
            "    {{\n      \"@id\": \"nk:hub-{}\",\n      \"@type\": \"nk:Hub\",\n      \"hubId\": \"{}\",\n      \"name\": \"{}\",\n      \"city\": \"{}\",\n      \"dwellLimitHours\": {}\n    }}",
            esc(&hub.hub_id), esc(&hub.hub_id), esc(&hub.name), esc(&hub.city), hub.dwell_limit
        ));
    }
    for item in sorted_evals(results) {
        let mut extra = String::new();
        if !item.via.trim().is_empty() {
            extra.push_str(&format!(",\n      \"viaHub\": \"{}\"", esc(&item.via)));
        }
        if item.lane_util_pct >= 0 {
            extra.push_str(&format!(",\n      \"laneUtilPct\": {}", item.lane_util_pct));
        }
        nodes.push(format!(
            "    {{\n      \"@id\": \"nk:shipment-{}\",\n      \"@type\": \"nk:Shipment\",\n      \"shipmentId\": \"{}\",\n      \"hub\": {{\n        \"@id\": \"nk:hub-{}\"\n      }},\n      \"cargo\": \"{}\",\n      \"originHub\": \"{}\",\n      \"destHub\": \"{}\",\n      \"status\": \"{}\",\n      \"priorityScore\": {},\n      \"congested\": {},\n      \"slaBreach\": {},\n      \"cargoSlaBreach\": {},\n      \"overDwell\": {},\n      \"missingHop\": {},\n      \"reeferBreach\": {},\n      \"carbonBreach\": {}{}\n    }}",
            esc(&item.shipment_id), esc(&item.shipment_id), esc(&item.hub_id), esc(&item.cargo),
            esc(&item.origin), esc(&item.dest), esc(&item.status), item.priority,
            ttl_bool(item.congested), ttl_bool(item.sla_breach), ttl_bool(item.cargo_sla_breach),
            ttl_bool(item.over_dwell), ttl_bool(item.missing_hop), ttl_bool(item.reefer_breach),
            ttl_bool(item.carbon_breach), extra
        ));
    }
    for item in sorted_unknowns(unknown) {
        nodes.push(format!(
            "    {{\n      \"@id\": \"nk:unknown-{}\",\n      \"@type\": \"nk:UnknownHub\",\n      \"shipmentId\": \"{}\",\n      \"rawHub\": \"{}\",\n      \"cargo\": \"{}\",\n      \"quarantined\": true\n    }}",
            esc(&item.shipment_id), esc(&item.shipment_id), esc(&item.raw_hub), esc(&item.cargo)
        ));
    }
    let mut out = String::new();
    out.push_str("{\n  \"@context\": {\n    \"nk\": \"https://nordkai.example/ontology#\",\n    \"hub\": {\n      \"@id\": \"nk:hub\",\n      \"@type\": \"@id\"\n    }\n  },\n  \"@graph\": [\n");
    for (index, node) in nodes.iter().enumerate() {
        out.push_str(node);
        if index + 1 < nodes.len() {
            out.push(',');
        }
        out.push('\n');
    }
    out.push_str("  ]\n}\n");
    out
}

fn turtle_subject(out: &mut String, subject: &str, type_name: &str, pairs: &[(&str, String)]) {
    out.push_str(&format!("nk:{subject} a nk:{type_name} ;\n"));
    for (index, (predicate, object)) in pairs.iter().enumerate() {
        let end = if index + 1 == pairs.len() { " .\n" } else { " ;\n" };
        out.push_str(&format!("    nk:{predicate} {object}{end}"));
    }
}

fn render_turtle(
    hubs: &HashMap<String, Hub>,
    results: &[Eval],
    unknown: &[UnknownHub],
) -> String {
    let mut out = String::from("@prefix nk: <https://nordkai.example/ontology#> .\n\n");
    for hub_id in sorted_hub_ids(hubs) {
        let hub = hubs.get(&hub_id).unwrap();
        let pairs = vec![
            ("hubId", format!("\"{}\"", esc(&hub.hub_id))),
            ("name", format!("\"{}\"", esc(&hub.name))),
            ("city", format!("\"{}\"", esc(&hub.city))),
            ("dwellLimitHours", hub.dwell_limit.to_string()),
        ];
        turtle_subject(&mut out, &format!("hub-{}", hub.hub_id), "Hub", &pairs);
    }
    for item in sorted_evals(results) {
        let mut pairs = vec![
            ("shipmentId", format!("\"{}\"", esc(&item.shipment_id))),
            ("hub", format!("nk:hub-{}", item.hub_id)),
            ("cargo", format!("\"{}\"", esc(&item.cargo))),
            ("originHub", format!("\"{}\"", esc(&item.origin))),
            ("destHub", format!("\"{}\"", esc(&item.dest))),
        ];
        if !item.via.trim().is_empty() {
            pairs.push(("viaHub", format!("\"{}\"", esc(&item.via))));
        }
        pairs.push(("status", format!("\"{}\"", esc(&item.status))));
        pairs.push(("priorityScore", item.priority.to_string()));
        if item.lane_util_pct >= 0 {
            pairs.push(("laneUtilPct", item.lane_util_pct.to_string()));
        }
        for (key, value) in [
            ("congested", item.congested),
            ("slaBreach", item.sla_breach),
            ("cargoSlaBreach", item.cargo_sla_breach),
            ("overDwell", item.over_dwell),
            ("missingHop", item.missing_hop),
            ("reeferBreach", item.reefer_breach),
            ("carbonBreach", item.carbon_breach),
        ] {
            pairs.push((key, ttl_bool(value).to_string()));
        }
        turtle_subject(&mut out, &format!("shipment-{}", item.shipment_id), "Shipment", &pairs);
    }
    for item in sorted_unknowns(unknown) {
        let pairs = vec![
            ("shipmentId", format!("\"{}\"", esc(&item.shipment_id))),
            ("rawHub", format!("\"{}\"", esc(&item.raw_hub))),
            ("cargo", format!("\"{}\"", esc(&item.cargo))),
            ("quarantined", "true".to_string()),
        ];
        turtle_subject(&mut out, &format!("unknown-{}", item.shipment_id), "UnknownHub", &pairs);
    }
    out
}

fn priority_score(
    status: &str,
    breach: bool,
    cargo_over: bool,
    over: bool,
    missing: bool,
    congested: bool,
    reefer_over: bool,
    carbon_over: bool,
) -> i32 {
    let mut score = 0;
    if status == "delayed" {
        score += 40;
    }
    if breach {
        score += 25;
    }
    if cargo_over {
        score += 20;
    }
    if over {
        score += 15;
    }
    if missing {
        score += 10;
    }
    if congested {
        score += 5;
    }
    if reefer_over {
        score += 12;
    }
    if carbon_over {
        score += 8;
    }
    score
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 3 {
        eprintln!(
            "usage: delay_loop hubs.csv shipments.csv [--counts|--schema|--validate|--explain|--export=jsonld|--export=turtle]"
        );
        std::process::exit(2);
    }
    let counts_only = args.iter().any(|a| a == "--counts");
    let mode = if args.iter().any(|a| a == "--schema") {
        "schema"
    } else if args.iter().any(|a| a == "--validate") {
        "validate"
    } else if args.iter().any(|a| a == "--explain") {
        "explain"
    } else if args.iter().any(|a| a == "--export=jsonld" || a == "--export=turtle") {
        "export"
    } else {
        "run"
    };
    let export_format = if args.iter().any(|a| a == "--export=turtle") {
        "turtle"
    } else {
        "jsonld"
    };

    let mut hubs: HashMap<String, Hub> = HashMap::new();
    let hub_lines = read_lines(&args[1]);
    for line in hub_lines.iter().skip(1) {
        let cols = split_csv(line);
        if cols.len() < 3 {
            continue;
        }
        hubs.insert(
            cols[0].to_string(),
            Hub {
                hub_id: cols[0].to_string(),
                name: cols[1].to_string(),
                city: cols[2].to_string(),
                dwell_limit: if cols.len() > 3 && !cols[3].is_empty() {
                    parse_i32(cols[3])
                } else {
                    -1
                },
            },
        );
    }

    let mut rows = 0i32;
    let mut on_time = 0i32;
    let mut delayed = 0i32;
    let mut unknown_hub = 0i32;
    let mut sla_breach = 0i32;
    let mut missing_hop = 0i32;
    let mut over_dwell = 0i32;
    let mut cargo_breach = 0i32;
    let mut reefer_breach = 0i32;
    let mut carbon_breach = 0i32;
    let mut top_priority = String::new();
    let mut top_score = -1i32;
    let lanes = load_lanes(&args[1]);
    let cargo_sla = load_keyed_csv(&args[1], "cargo_sla.csv");
    let capacity = load_keyed_csv(&args[1], "hub_capacity.csv");
    let reefer_limits = load_reefer_limits(&args[1]);
    let carbon_budget = load_keyed_csv(&args[1], "carbon_budget.csv");
    let ship_lines = read_lines(&args[2]);
    let mut out = io::stdout();

    let mut results: Vec<Eval> = Vec::new();
    let mut unknown: Vec<UnknownHub> = Vec::new();
    let mut mapped_at: HashMap<String, i32> = HashMap::new();
    for line in ship_lines.iter().skip(1) {
        let cols = split_csv(line);
        if cols.len() < 5 {
            continue;
        }
        if hubs.contains_key(cols[1]) {
            *mapped_at.entry(cols[1].to_string()).or_insert(0) += 1;
        }
    }
    let mut congested_hubs: Vec<String> = mapped_at
        .iter()
        .filter(|(hub_id, count)| {
            capacity
                .get(*hub_id)
                .is_some_and(|limit| **count > *limit)
        })
        .map(|(hub_id, _)| hub_id.clone())
        .collect();
    congested_hubs.sort();

    for line in ship_lines.iter().skip(1) {
        let cols = split_csv(line);
        if cols.len() < 5 {
            continue;
        }
        let shipment_id = cols[0];
        let hub_id = cols[1];
        let eta = parse_i32(cols[2]);
        let actual = parse_i32(cols[3]);
        let cargo = cols[4];
        let origin = if cols.len() > 5 { cols[5] } else { "" };
        let dest = if cols.len() > 6 { cols[6] } else { "" };
        let via = if cols.len() > 7 { cols[7] } else { "" };
        let dwell = if cols.len() > 8 && !cols[8].is_empty() {
            parse_i32(cols[8])
        } else {
            0
        };
        let has_reefer = cols.len() > 9 && !cols[9].is_empty();
        let reefer_c = if has_reefer { parse_i32(cols[9]) } else { 0 };
        let has_carbon = cols.len() > 10 && !cols[10].is_empty();
        let carbon_kg = if has_carbon { parse_i32(cols[10]) } else { 0 };
        let hub_info = match hubs.get(hub_id) {
            Some(hub) => (hub.name.clone(), hub.dwell_limit),
            None => {
                unknown_hub += 1;
                unknown.push(UnknownHub {
                    shipment_id: shipment_id.to_string(),
                    raw_hub: hub_id.to_string(),
                    cargo: cargo.to_string(),
                });
                if mode == "run" && !counts_only {
                    let _ = writeln!(out, "quarantine {shipment_id} raw={hub_id}");
                }
                continue;
            }
        };
        let late = actual - eta;
        let status = if late > 0 { "delayed" } else { "on_time" };
        let lane_key = format!("{origin}\t{dest}");
        let breach = lanes.get(&lane_key).is_some_and(|allowed| actual > *allowed);
        let sla = if breach { "breach" } else { "ok" };
        if breach {
            sla_breach += 1;
        }
        let hops = if via.is_empty() { 1 } else { 2 };
        let missing = !via.is_empty() && !hubs.contains_key(via);
        if missing {
            missing_hop += 1;
        }
        let missing_label = if missing { "yes" } else { "no" };
        let (hub_name, dwell_limit) = hub_info;
        let over = dwell_limit >= 0 && dwell > dwell_limit;
        if over {
            over_dwell += 1;
        }
        let over_label = if over { "yes" } else { "no" };
        let cargo_over = cargo_sla.get(cargo).is_some_and(|allowed| actual > *allowed);
        let cargo_flag = if cargo_over { "breach" } else { "ok" };
        if cargo_over {
            cargo_breach += 1;
        }
        let congested = congested_hubs.iter().any(|id| id == hub_id);
        let congested_label = if congested { "yes" } else { "no" };
        let lane_allowed = lanes.get(&lane_key).copied();
        let lane_util_label = lane_allowed
            .filter(|allowed| *allowed > 0)
            .map(|allowed| format!("{}%", 100 * actual / allowed))
            .unwrap_or_else(|| "n/a".to_string());
        let reefer_over = reefer_limits.get(cargo).is_some_and(|limit| {
            has_reefer && (reefer_c < limit.min_c || reefer_c > limit.max_c)
        });
        let reefer_flag = if reefer_over { "breach" } else { "ok" };
        if reefer_over {
            reefer_breach += 1;
        }
        let carbon_over = carbon_budget.get(cargo).is_some_and(|cap| {
            has_carbon && carbon_kg > *cap
        });
        let carbon_flag = if carbon_over { "breach" } else { "ok" };
        if carbon_over {
            carbon_breach += 1;
        }
        let priority = priority_score(
            status, breach, cargo_over, over, missing, congested, reefer_over, carbon_over,
        );
        if priority > top_score
            || (priority == top_score
                && (top_priority.is_empty() || shipment_id < top_priority.as_str()))
        {
            top_score = priority;
            top_priority = shipment_id.to_string();
        }
        if late > 0 {
            delayed += 1;
        } else {
            on_time += 1;
        }
        rows += 1;
        results.push(Eval {
            shipment_id: shipment_id.to_string(),
            hub_id: hub_id.to_string(),
            cargo: cargo.to_string(),
            origin: origin.to_string(),
            dest: dest.to_string(),
            via: via.to_string(),
            status: status.to_string(),
            has_reefer,
            has_carbon,
            lane_util_pct: lane_allowed
                .filter(|allowed| *allowed > 0)
                .map(|allowed| 100 * actual / allowed)
                .unwrap_or(-1),
            priority,
            sla_breach: breach,
            cargo_sla_breach: cargo_over,
            over_dwell: over,
            missing_hop: missing,
            congested,
            reefer_breach: reefer_over,
            carbon_breach: carbon_over,
        });
        if mode == "run" && !counts_only {
            let _ = writeln!(
                out,
                "{shipment_id}  {hub_name}  {cargo}  {status}  late={late}h  sla={sla}  hops={hops}  missing_hop={missing_label}  dwell={dwell}h  over_dwell={over_label}  cargo_sla={cargo_flag}  congested={congested_label}  lane_util={lane_util_label}  priority={priority}  reefer={reefer_flag}  carbon={carbon_flag}"
            );
        }
    }

    if top_priority.is_empty() {
        top_priority = "none".to_string();
    }

    if mode == "schema" {
        let schema = render_schema(&hub_lines, &results, &unknown, &args[1]);
        let _ = out.write_all(schema.as_bytes());
        return;
    }
    if mode == "validate" {
        let (text, failed) = render_validate(
            &hub_lines,
            &ship_lines,
            &results,
            &unknown,
            &hubs,
            &lanes,
            &cargo_sla,
            &capacity,
            &reefer_limits,
            &carbon_budget,
        );
        let _ = out.write_all(text.as_bytes());
        if failed > 0 {
            std::process::exit(1);
        }
        return;
    }
    if mode == "explain" {
        let text = render_explain(&results, &top_priority);
        let _ = out.write_all(text.as_bytes());
        return;
    }
    if mode == "export" {
        let text = if export_format == "turtle" {
            render_turtle(&hubs, &results, &unknown)
        } else {
            render_jsonld(&hubs, &results, &unknown)
        };
        let _ = out.write_all(text.as_bytes());
        return;
    }

    let congested_list = if congested_hubs.is_empty() {
        "none".to_string()
    } else {
        congested_hubs.join(",")
    };

    if counts_only {
        let _ = writeln!(out, "rows\t{rows}");
        let _ = writeln!(out, "on_time\t{on_time}");
        let _ = writeln!(out, "delayed\t{delayed}");
        let _ = writeln!(out, "unknown_hub\t{unknown_hub}");
        let _ = writeln!(out, "sla_breach\t{sla_breach}");
        let _ = writeln!(out, "missing_hop\t{missing_hop}");
        let _ = writeln!(out, "over_dwell\t{over_dwell}");
        let ingested = rows + unknown_hub;
        let _ = writeln!(out, "ingested\t{ingested}");
        let _ = writeln!(out, "mapped\t{rows}");
        let _ = writeln!(out, "cargo_breach\t{cargo_breach}");
        let congested_n = congested_hubs.len();
        let _ = writeln!(out, "congested_hubs\t{congested_n}");
        let _ = writeln!(out, "reefer_breach\t{reefer_breach}");
        let _ = writeln!(out, "carbon_breach\t{carbon_breach}");
        let _ = writeln!(out, "top_priority\t{top_priority}");
    } else {
        let ingested = rows + unknown_hub;
        let _ = writeln!(
            out,
            "summary ingested={ingested} mapped={rows} unknown_hub={unknown_hub} sla_breach={sla_breach} missing_hop={missing_hop} over_dwell={over_dwell} cargo_breach={cargo_breach} congested_hubs={congested_list} reefer_breach={reefer_breach} carbon_breach={carbon_breach} top_priority={top_priority}"
        );
    }
    if unknown_hub > 0 {
        std::process::exit(1);
    }
}
