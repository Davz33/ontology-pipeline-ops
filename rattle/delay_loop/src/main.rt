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
    name: String,
    dwell_limit: i32,
}

struct ReeferLimit {
    min_c: i32,
    max_c: i32,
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
        eprintln!("usage: delay_loop hubs.csv shipments.csv [--counts]");
        std::process::exit(2);
    }
    let counts_only = args.iter().any(|a| a == "--counts");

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
                name: cols[1].to_string(),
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
            if !counts_only {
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
        if !counts_only {
            let _ = writeln!(
                out,
                "{shipment_id}  {hub_name}  {cargo}  {status}  late={late}h  sla={sla}  hops={hops}  missing_hop={missing_label}  dwell={dwell}h  over_dwell={over_label}  cargo_sla={cargo_flag}  congested={congested_label}  lane_util={lane_util_label}  priority={priority}  reefer={reefer_flag}  carbon={carbon_flag}"
            );
        }
    }

    if top_priority.is_empty() {
        top_priority = "none".to_string();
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
