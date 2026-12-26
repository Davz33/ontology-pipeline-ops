// Schema, validation, explain, and RDF export for the C++ delay loop.
// Included from main.cpp after sibling_file so it can reuse the CSV loaders.

#pragma once

struct UnknownHub {
    std::string shipment_id;
    std::string raw_hub;
    std::string cargo;
};

struct Eval {
    std::string shipment_id;
    std::string hub_id;
    std::string cargo;
    std::string origin;
    std::string dest;
    std::string via;
    std::string status;
    int eta_hours;
    int actual_hours;
    int dwell_hours;
    bool has_reefer;
    int reefer_c;
    bool has_carbon;
    int carbon_kg;
    int hops;
    int lane_util_pct;
    int priority;
    bool sla_breach;
    bool cargo_sla_breach;
    bool over_dwell;
    bool missing_hop;
    bool congested;
    bool reefer_breach;
    bool carbon_breach;
};

static std::string trim_ws(const std::string& value) {
    size_t start = value.find_first_not_of(" \t\r\n");
    if (start == std::string::npos) {
        return "";
    }
    size_t end = value.find_last_not_of(" \t\r\n");
    return value.substr(start, end - start + 1);
}

static int csv_row_count(const std::string& path) {
    try {
        auto lines = read_lines(path);
        return lines.size() > 0 ? static_cast<int>(lines.size()) - 1 : 0;
    } catch (const std::runtime_error&) {
        return 0;
    }
}

static std::string json_escape(const std::string& value) {
    std::string out;
    for (char c : value) {
        if (c == '"' || c == '\\') {
            out.push_back('\\');
        }
        out.push_back(c);
    }
    return out;
}

static std::string ttl_bool(bool value) {
    return value ? "true" : "false";
}

static std::string render_schema(
    const std::vector<std::string>& hub_lines,
    const std::vector<Eval>& results,
    const std::vector<UnknownHub>& unknown,
    const std::string& hubs_path
) {
    int origins = 0;
    int dests = 0;
    int vias = 0;
    for (const auto& item : results) {
        if (!item.origin.empty()) {
            origins += 1;
        }
        if (!item.dest.empty()) {
            dests += 1;
        }
        if (!trim_ws(item.via).empty()) {
            vias += 1;
        }
    }
    int hub_rows = hub_lines.size() > 0 ? static_cast<int>(hub_lines.size()) - 1 : 0;
    std::ostringstream out;
    out << "class Hub instances=" << hub_rows
        << " properties=hub_id,name,city,dwell_limit_hours\n";
    out << "class Shipment instances=" << results.size()
        << " properties=shipment_id,hub_id,eta_hours,actual_hours,cargo,origin_hub,"
           "dest_hub,via_hub,dwell_hours,status,sla_breach,hop_count,missing_hop,"
           "over_dwell,cargo_sla_breach,congested,lane_util_pct,priority_score,"
           "reefer_c,reefer_breach,carbon_kg,carbon_breach\n";
    out << "class UnknownHub instances=" << unknown.size()
        << " properties=shipment_id,raw_hub,cargo\n";
    out << "relation Shipment->Hub via hub_id count=" << results.size() << "\n";
    out << "relation Shipment->Hub via origin_hub count=" << origins << "\n";
    out << "relation Shipment->Hub via dest_hub count=" << dests << "\n";
    out << "relation Shipment->Hub via via_hub count=" << vias << "\n";
    out << "relation UnknownHub->Hub via raw_hub quarantined=" << unknown.size() << "\n";
    out << "type Lane instances=" << csv_row_count(sibling_file(hubs_path, "lanes.csv"))
        << " properties=origin_hub,dest_hub,allowed_hours\n";
    out << "type CargoRule instances="
        << csv_row_count(sibling_file(hubs_path, "cargo_sla.csv"))
        << " properties=cargo,allowed_hours\n";
    out << "type ReeferRule instances="
        << csv_row_count(sibling_file(hubs_path, "reefer_limits.csv"))
        << " properties=cargo,min_c,max_c\n";
    out << "type CarbonBudget instances="
        << csv_row_count(sibling_file(hubs_path, "carbon_budget.csv"))
        << " properties=cargo,max_kg_co2\n";
    out << "type HubCapacity instances="
        << csv_row_count(sibling_file(hubs_path, "hub_capacity.csv"))
        << " properties=hub_id,max_open\n";
    return out.str();
}

static std::string render_validate(
    const std::vector<std::string>& hub_lines,
    const std::vector<std::string>& ship_lines,
    const std::vector<Eval>& results,
    const std::vector<UnknownHub>& unknown,
    const std::unordered_map<std::string, Hub>& hubs,
    const std::unordered_map<std::string, int>& lanes,
    const std::unordered_map<std::string, int>& cargo_sla,
    const std::unordered_map<std::string, int>& capacity,
    const std::unordered_map<std::string, ReeferLimit>& reefer_limits,
    const std::unordered_map<std::string, int>& carbon_budget
) {
    std::unordered_map<std::string, int> hub_counts;
    for (size_t i = 1; i < hub_lines.size(); ++i) {
        auto cols = split_csv(hub_lines[i]);
        if (cols.size() >= 3) {
            hub_counts[cols[0]] += 1;
        }
    }
    std::unordered_map<std::string, int> ship_counts;
    int negative = 0;
    for (size_t i = 1; i < ship_lines.size(); ++i) {
        auto cols = split_csv(ship_lines[i]);
        if (cols.size() < 5) {
            continue;
        }
        ship_counts[cols[0]] += 1;
        int eta = std::stoi(cols[2]);
        int actual = std::stoi(cols[3]);
        int dwell = cols.size() > 8 && !cols[8].empty() ? std::stoi(cols[8]) : 0;
        if (eta < 0 || actual < 0 || dwell < 0) {
            negative += 1;
        }
    }
    int dup_hubs = 0;
    for (const auto& entry : hub_counts) {
        if (entry.second > 1) {
            dup_hubs += entry.second - 1;
        }
    }
    int dup_ships = 0;
    for (const auto& entry : ship_counts) {
        if (entry.second > 1) {
            dup_ships += entry.second - 1;
        }
    }
    int missing_via = 0;
    int missing_lane = 0;
    int missing_cargo = 0;
    int missing_reefer = 0;
    int missing_carbon = 0;
    for (const auto& item : results) {
        if (item.missing_hop) {
            missing_via += 1;
        }
        if (lanes.find(item.origin + "\t" + item.dest) == lanes.end()) {
            missing_lane += 1;
        }
        if (cargo_sla.find(item.cargo) == cargo_sla.end()) {
            missing_cargo += 1;
        }
        if (item.has_reefer && reefer_limits.find(item.cargo) == reefer_limits.end()) {
            missing_reefer += 1;
        }
        if (item.has_carbon && carbon_budget.find(item.cargo) == carbon_budget.end()) {
            missing_carbon += 1;
        }
    }
    int missing_capacity = 0;
    for (const auto& entry : hubs) {
        if (capacity.find(entry.first) == capacity.end()) {
            missing_capacity += 1;
        }
    }
    struct Check {
        std::string name;
        int count;
        bool failed;
    };
    std::vector<Check> checks = {
        {"duplicate_hub_ids", dup_hubs, dup_hubs > 0},
        {"duplicate_shipment_ids", dup_ships, dup_ships > 0},
        {"unknown_hubs", static_cast<int>(unknown.size()), false},
        {"missing_via_hub", missing_via, false},
        {"missing_lane_rule", missing_lane, false},
        {"missing_cargo_rule", missing_cargo, false},
        {"missing_capacity_rule", missing_capacity, false},
        {"missing_reefer_rule", missing_reefer, false},
        {"missing_carbon_rule", missing_carbon, false},
        {"negative_hours", negative, negative > 0},
    };
    int failed = 0;
    int warned = 0;
    std::ostringstream out;
    for (const auto& check : checks) {
        const char* status = "ok";
        if (check.failed) {
            status = "fail";
            failed += 1;
        } else if (check.count > 0) {
            status = "warn";
            warned += 1;
        }
        out << "check " << check.name << " status=" << status
            << " detail=" << check.count << "\n";
    }
    const char* overall = failed > 0 ? "fail" : (warned > 0 ? "warn" : "ok");
    out << "validate status=" << overall << " fail=" << failed
        << " warn=" << warned << "\n";
    return out.str();
}

static std::string explain_line(const Eval& item) {
    int delayed = item.status == "delayed" ? 40 : 0;
    int lane = item.sla_breach ? 25 : 0;
    int cargo = item.cargo_sla_breach ? 20 : 0;
    int over = item.over_dwell ? 15 : 0;
    int missing = item.missing_hop ? 10 : 0;
    int congested = item.congested ? 5 : 0;
    int reefer = item.reefer_breach ? 12 : 0;
    int carbon = item.carbon_breach ? 8 : 0;
    std::ostringstream out;
    out << "explain " << item.shipment_id << " total=" << item.priority
        << " delayed=+" << delayed << " lane=+" << lane << " cargo=+" << cargo
        << " over_dwell=+" << over << " missing_hop=+" << missing
        << " congested=+" << congested << " reefer=+" << reefer
        << " carbon=+" << carbon;
    return out.str();
}

static std::vector<Eval> sorted_evals(const std::vector<Eval>& results) {
    std::vector<Eval> ordered = results;
    std::sort(ordered.begin(), ordered.end(), [](const Eval& a, const Eval& b) {
        return a.shipment_id < b.shipment_id;
    });
    return ordered;
}

static std::string render_explain(
    const std::vector<Eval>& results,
    const std::string& top_priority
) {
    auto ordered = sorted_evals(results);
    std::ostringstream out;
    for (const auto& item : ordered) {
        out << explain_line(item) << "\n";
    }
    int top_score = 0;
    for (const auto& item : ordered) {
        if (item.shipment_id == top_priority) {
            top_score = item.priority;
        }
    }
    out << "explain top=" << top_priority << " total=" << top_score << "\n";
    return out.str();
}

static std::vector<std::string> sorted_keys(
    const std::unordered_map<std::string, Hub>& hubs
) {
    std::vector<std::string> keys;
    for (const auto& entry : hubs) {
        keys.push_back(entry.first);
    }
    std::sort(keys.begin(), keys.end());
    return keys;
}

static std::vector<UnknownHub> sorted_unknowns(const std::vector<UnknownHub>& unknown) {
    std::vector<UnknownHub> ordered = unknown;
    std::sort(ordered.begin(), ordered.end(), [](const UnknownHub& a, const UnknownHub& b) {
        return a.shipment_id < b.shipment_id;
    });
    return ordered;
}

static std::string render_jsonld(
    const std::unordered_map<std::string, Hub>& hubs,
    const std::vector<Eval>& results,
    const std::vector<UnknownHub>& unknown
) {
    auto hub_ids = sorted_keys(hubs);
    auto ordered = sorted_evals(results);
    auto unknown_sorted = sorted_unknowns(unknown);
    std::vector<std::string> nodes;
    for (const auto& hub_id : hub_ids) {
        const auto& hub = hubs.at(hub_id);
        std::ostringstream node;
        node << "    {\n";
        node << "      \"@id\": \"nk:hub-" << json_escape(hub.hub_id) << "\",\n";
        node << "      \"@type\": \"nk:Hub\",\n";
        node << "      \"hubId\": \"" << json_escape(hub.hub_id) << "\",\n";
        node << "      \"name\": \"" << json_escape(hub.name) << "\",\n";
        node << "      \"city\": \"" << json_escape(hub.city) << "\",\n";
        node << "      \"dwellLimitHours\": " << hub.dwell_limit << "\n";
        node << "    }";
        nodes.push_back(node.str());
    }
    for (const auto& item : ordered) {
        std::ostringstream node;
        node << "    {\n";
        node << "      \"@id\": \"nk:shipment-" << json_escape(item.shipment_id) << "\",\n";
        node << "      \"@type\": \"nk:Shipment\",\n";
        node << "      \"shipmentId\": \"" << json_escape(item.shipment_id) << "\",\n";
        node << "      \"hub\": {\n";
        node << "        \"@id\": \"nk:hub-" << json_escape(item.hub_id) << "\"\n";
        node << "      },\n";
        node << "      \"cargo\": \"" << json_escape(item.cargo) << "\",\n";
        node << "      \"originHub\": \"" << json_escape(item.origin) << "\",\n";
        node << "      \"destHub\": \"" << json_escape(item.dest) << "\",\n";
        node << "      \"status\": \"" << json_escape(item.status) << "\",\n";
        node << "      \"priorityScore\": " << item.priority << ",\n";
        node << "      \"congested\": " << ttl_bool(item.congested) << ",\n";
        node << "      \"slaBreach\": " << ttl_bool(item.sla_breach) << ",\n";
        node << "      \"cargoSlaBreach\": " << ttl_bool(item.cargo_sla_breach) << ",\n";
        node << "      \"overDwell\": " << ttl_bool(item.over_dwell) << ",\n";
        node << "      \"missingHop\": " << ttl_bool(item.missing_hop) << ",\n";
        node << "      \"reeferBreach\": " << ttl_bool(item.reefer_breach) << ",\n";
        node << "      \"carbonBreach\": " << ttl_bool(item.carbon_breach);
        if (!trim_ws(item.via).empty()) {
            node << ",\n      \"viaHub\": \"" << json_escape(item.via) << "\"";
        }
        if (item.lane_util_pct >= 0) {
            node << ",\n      \"laneUtilPct\": " << item.lane_util_pct;
        }
        node << "\n    }";
        nodes.push_back(node.str());
    }
    for (const auto& item : unknown_sorted) {
        std::ostringstream node;
        node << "    {\n";
        node << "      \"@id\": \"nk:unknown-" << json_escape(item.shipment_id) << "\",\n";
        node << "      \"@type\": \"nk:UnknownHub\",\n";
        node << "      \"shipmentId\": \"" << json_escape(item.shipment_id) << "\",\n";
        node << "      \"rawHub\": \"" << json_escape(item.raw_hub) << "\",\n";
        node << "      \"cargo\": \"" << json_escape(item.cargo) << "\",\n";
        node << "      \"quarantined\": true\n";
        node << "    }";
        nodes.push_back(node.str());
    }
    std::ostringstream out;
    out << "{\n";
    out << "  \"@context\": {\n";
    out << "    \"nk\": \"https://nordkai.example/ontology#\",\n";
    out << "    \"hub\": {\n";
    out << "      \"@id\": \"nk:hub\",\n";
    out << "      \"@type\": \"@id\"\n";
    out << "    }\n";
    out << "  },\n";
    out << "  \"@graph\": [\n";
    for (size_t i = 0; i < nodes.size(); ++i) {
        out << nodes[i];
        if (i + 1 < nodes.size()) {
            out << ",";
        }
        out << "\n";
    }
    out << "  ]\n";
    out << "}\n";
    return out.str();
}

static void turtle_subject(
    std::ostringstream& out,
    const std::string& subject,
    const std::string& type,
    const std::vector<std::pair<std::string, std::string>>& pairs
) {
    out << "nk:" << subject << " a nk:" << type << " ;\n";
    for (size_t i = 0; i < pairs.size(); ++i) {
        out << "    nk:" << pairs[i].first << " " << pairs[i].second;
        if (i + 1 == pairs.size()) {
            out << " .\n";
        } else {
            out << " ;\n";
        }
    }
}

static std::string render_turtle(
    const std::unordered_map<std::string, Hub>& hubs,
    const std::vector<Eval>& results,
    const std::vector<UnknownHub>& unknown
) {
    auto hub_ids = sorted_keys(hubs);
    auto ordered = sorted_evals(results);
    auto unknown_sorted = sorted_unknowns(unknown);
    std::ostringstream out;
    out << "@prefix nk: <https://nordkai.example/ontology#> .\n\n";
    for (const auto& hub_id : hub_ids) {
        const auto& hub = hubs.at(hub_id);
        std::vector<std::pair<std::string, std::string>> pairs = {
            {"hubId", "\"" + json_escape(hub.hub_id) + "\""},
            {"name", "\"" + json_escape(hub.name) + "\""},
            {"city", "\"" + json_escape(hub.city) + "\""},
            {"dwellLimitHours", std::to_string(hub.dwell_limit)},
        };
        turtle_subject(out, "hub-" + hub.hub_id, "Hub", pairs);
    }
    for (const auto& item : ordered) {
        std::vector<std::pair<std::string, std::string>> pairs = {
            {"shipmentId", "\"" + json_escape(item.shipment_id) + "\""},
            {"hub", "nk:hub-" + item.hub_id},
            {"cargo", "\"" + json_escape(item.cargo) + "\""},
            {"originHub", "\"" + json_escape(item.origin) + "\""},
            {"destHub", "\"" + json_escape(item.dest) + "\""},
        };
        if (!trim_ws(item.via).empty()) {
            pairs.push_back({"viaHub", "\"" + json_escape(item.via) + "\""});
        }
        pairs.push_back({"status", "\"" + json_escape(item.status) + "\""});
        pairs.push_back({"priorityScore", std::to_string(item.priority)});
        if (item.lane_util_pct >= 0) {
            pairs.push_back({"laneUtilPct", std::to_string(item.lane_util_pct)});
        }
        pairs.push_back({"congested", ttl_bool(item.congested)});
        pairs.push_back({"slaBreach", ttl_bool(item.sla_breach)});
        pairs.push_back({"cargoSlaBreach", ttl_bool(item.cargo_sla_breach)});
        pairs.push_back({"overDwell", ttl_bool(item.over_dwell)});
        pairs.push_back({"missingHop", ttl_bool(item.missing_hop)});
        pairs.push_back({"reeferBreach", ttl_bool(item.reefer_breach)});
        pairs.push_back({"carbonBreach", ttl_bool(item.carbon_breach)});
        turtle_subject(out, "shipment-" + item.shipment_id, "Shipment", pairs);
    }
    for (const auto& item : unknown_sorted) {
        std::vector<std::pair<std::string, std::string>> pairs = {
            {"shipmentId", "\"" + json_escape(item.shipment_id) + "\""},
            {"rawHub", "\"" + json_escape(item.raw_hub) + "\""},
            {"cargo", "\"" + json_escape(item.cargo) + "\""},
            {"quarantined", "true"},
        };
        turtle_subject(out, "unknown-" + item.shipment_id, "UnknownHub", pairs);
    }
    return out.str();
}
