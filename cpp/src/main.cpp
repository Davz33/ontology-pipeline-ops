// Read hubs.csv and shipments.csv, link each shipment to a hub,
// and mark delayed when actual_hours - eta_hours > 0.

#include <algorithm>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>

struct Hub {
    std::string hub_id;
    std::string name;
    std::string city;
    int dwell_limit;
};

struct ReeferLimit {
    int min_c;
    int max_c;
};

struct Shipment {
    std::string shipment_id;
    std::string hub_id;
    int eta_hours;
    int actual_hours;
    std::string cargo;
    std::string origin;
    std::string dest;
    std::string via;
    int dwell_hours;
    bool has_reefer;
    int reefer_c;
    bool has_carbon;
    int carbon_kg;
};

static std::vector<std::string> split_csv(const std::string& line) {
    std::vector<std::string> fields;
    std::string field;
    std::stringstream stream(line);
    while (std::getline(stream, field, ',')) {
        fields.push_back(field);
    }
    return fields;
}

static std::vector<std::string> read_lines(const std::string& path) {
    std::ifstream in(path);
    if (!in) {
        throw std::runtime_error("cannot open " + path);
    }
    std::vector<std::string> lines;
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }
        if (!line.empty()) {
            lines.push_back(line);
        }
    }
    return lines;
}

static std::string sibling_file(const std::string& path, const std::string& name) {
    auto slash = path.find_last_of('/');
    if (slash == std::string::npos) {
        return name;
    }
    return path.substr(0, slash + 1) + name;
}

static std::unordered_map<std::string, int> load_lanes(const std::string& hubs_path) {
    std::unordered_map<std::string, int> lanes;
    std::vector<std::string> lines;
    try {
        lines = read_lines(sibling_file(hubs_path, "lanes.csv"));
    } catch (const std::runtime_error&) {
        return lanes;
    }
    for (size_t i = 1; i < lines.size(); ++i) {
        auto cols = split_csv(lines[i]);
        if (cols.size() < 3) {
            continue;
        }
        lanes[cols[0] + "\t" + cols[1]] = std::stoi(cols[2]);
    }
    return lanes;
}

static std::unordered_map<std::string, int> load_keyed_csv(
    const std::string& hubs_path,
    const std::string& name
) {
    std::unordered_map<std::string, int> table;
    std::vector<std::string> lines;
    try {
        lines = read_lines(sibling_file(hubs_path, name));
    } catch (const std::runtime_error&) {
        return table;
    }
    for (size_t i = 1; i < lines.size(); ++i) {
        auto cols = split_csv(lines[i]);
        if (cols.size() < 2) {
            continue;
        }
        table[cols[0]] = std::stoi(cols[1]);
    }
    return table;
}

static std::unordered_map<std::string, ReeferLimit> load_reefer_limits(
    const std::string& hubs_path
) {
    std::unordered_map<std::string, ReeferLimit> table;
    std::vector<std::string> lines;
    try {
        lines = read_lines(sibling_file(hubs_path, "reefer_limits.csv"));
    } catch (const std::runtime_error&) {
        return table;
    }
    for (size_t i = 1; i < lines.size(); ++i) {
        auto cols = split_csv(lines[i]);
        if (cols.size() < 3) {
            continue;
        }
        table[cols[0]] = ReeferLimit{std::stoi(cols[1]), std::stoi(cols[2])};
    }
    return table;
}

static int priority_score(
    const char* status,
    bool sla_breach,
    bool cargo_over,
    bool over,
    bool missing,
    bool congested,
    bool reefer_over,
    bool carbon_over
) {
    int score = 0;
    if (std::string(status) == "delayed") {
        score += 40;
    }
    if (sla_breach) {
        score += 25;
    }
    if (cargo_over) {
        score += 20;
    }
    if (over) {
        score += 15;
    }
    if (missing) {
        score += 10;
    }
    if (congested) {
        score += 5;
    }
    if (reefer_over) {
        score += 12;
    }
    if (carbon_over) {
        score += 8;
    }
    return score;
}

#include "extras.h"

int main(int argc, char** argv) {
    if (argc < 3) {
        std::cerr << "usage: delay_loop hubs.csv shipments.csv "
                     "[--counts|--schema|--validate|--explain|--export=jsonld|--export=turtle]\n";
        return 2;
    }
    bool counts_only = false;
    std::string mode = "run";
    std::string export_format = "jsonld";
    for (int i = 3; i < argc; ++i) {
        std::string arg = argv[i];
        if (arg == "--counts") {
            counts_only = true;
        } else if (arg == "--schema") {
            mode = "schema";
        } else if (arg == "--validate") {
            mode = "validate";
        } else if (arg == "--explain") {
            mode = "explain";
        } else if (arg.rfind("--export=", 0) == 0) {
            mode = "export";
            export_format = arg.substr(9);
        }
    }

    std::unordered_map<std::string, Hub> hubs;
    auto hub_lines = read_lines(argv[1]);
    for (size_t i = 1; i < hub_lines.size(); ++i) {
        auto cols = split_csv(hub_lines[i]);
        if (cols.size() < 3) {
            continue;
        }
        int limit = -1;
        if (cols.size() > 3 && !cols[3].empty()) {
            limit = std::stoi(cols[3]);
        }
        hubs[cols[0]] = Hub{cols[0], cols[1], cols[2], limit};
    }

    int rows = 0;
    int on_time = 0;
    int delayed = 0;
    int unknown_hub = 0;
    int sla_breach = 0;
    int missing_hop = 0;
    int over_dwell = 0;
    int cargo_breach = 0;
    int reefer_breach = 0;
    int carbon_breach = 0;
    std::string top_priority;
    int top_score = -1;
    auto lanes = load_lanes(argv[1]);
    auto cargo_sla = load_keyed_csv(argv[1], "cargo_sla.csv");
    auto capacity = load_keyed_csv(argv[1], "hub_capacity.csv");
    auto reefer_limits = load_reefer_limits(argv[1]);
    auto carbon_budget = load_keyed_csv(argv[1], "carbon_budget.csv");
    auto ship_lines = read_lines(argv[2]);

    std::unordered_map<std::string, int> mapped_at;
    for (size_t i = 1; i < ship_lines.size(); ++i) {
        auto cols = split_csv(ship_lines[i]);
        if (cols.size() < 5) {
            continue;
        }
        if (hubs.find(cols[1]) != hubs.end()) {
            mapped_at[cols[1]] += 1;
        }
    }
    std::vector<std::string> congested_hubs;
    for (const auto& entry : mapped_at) {
        auto cap = capacity.find(entry.first);
        if (cap != capacity.end() && entry.second > cap->second) {
            congested_hubs.push_back(entry.first);
        }
    }
    std::sort(congested_hubs.begin(), congested_hubs.end());

    std::vector<Eval> results;
    std::vector<UnknownHub> unknown;

    for (size_t i = 1; i < ship_lines.size(); ++i) {
        auto cols = split_csv(ship_lines[i]);
        if (cols.size() < 5) {
            continue;
        }
        Shipment ship{
            cols[0],
            cols[1],
            std::stoi(cols[2]),
            std::stoi(cols[3]),
            cols[4],
            cols.size() > 5 ? cols[5] : "",
            cols.size() > 6 ? cols[6] : "",
            cols.size() > 7 ? cols[7] : "",
            cols.size() > 8 && !cols[8].empty() ? std::stoi(cols[8]) : 0,
            cols.size() > 9 && !cols[9].empty(),
            cols.size() > 9 && !cols[9].empty() ? std::stoi(cols[9]) : 0,
            cols.size() > 10 && !cols[10].empty(),
            cols.size() > 10 && !cols[10].empty() ? std::stoi(cols[10]) : 0,
        };
        auto found = hubs.find(ship.hub_id);
        if (found == hubs.end()) {
            unknown_hub += 1;
            unknown.push_back(UnknownHub{ship.shipment_id, ship.hub_id, ship.cargo});
            if (mode == "run" && !counts_only) {
                std::cout << "quarantine " << ship.shipment_id << " raw="
                          << ship.hub_id << "\n";
            }
            continue;
        }
        int late = ship.actual_hours - ship.eta_hours;
        const char* status = late > 0 ? "delayed" : "on_time";
        auto lane = lanes.find(ship.origin + "\t" + ship.dest);
        bool breach = lane != lanes.end() && ship.actual_hours > lane->second;
        const char* sla = breach ? "breach" : "ok";
        if (breach) {
            sla_breach += 1;
        }
        int hops = ship.via.empty() ? 1 : 2;
        bool missing = !ship.via.empty() && hubs.find(ship.via) == hubs.end();
        if (missing) {
            missing_hop += 1;
        }
        bool over = found->second.dwell_limit >= 0
            && ship.dwell_hours > found->second.dwell_limit;
        if (over) {
            over_dwell += 1;
        }
        auto cargo_allowed = cargo_sla.find(ship.cargo);
        bool cargo_over = cargo_allowed != cargo_sla.end()
            && ship.actual_hours > cargo_allowed->second;
        const char* cargo_flag = cargo_over ? "breach" : "ok";
        if (cargo_over) {
            cargo_breach += 1;
        }
        bool congested = std::find(
            congested_hubs.begin(), congested_hubs.end(), ship.hub_id
        ) != congested_hubs.end();
        int lane_util = -1;
        if (lane != lanes.end() && lane->second > 0) {
            lane_util = 100 * ship.actual_hours / lane->second;
        }
        std::string lane_util_label = lane_util >= 0 ? std::to_string(lane_util) + "%" : "n/a";
        bool reefer_over = false;
        auto reef = reefer_limits.find(ship.cargo);
        if (reef != reefer_limits.end() && ship.has_reefer) {
            reefer_over = ship.reefer_c < reef->second.min_c
                || ship.reefer_c > reef->second.max_c;
        }
        const char* reefer_flag = reefer_over ? "breach" : "ok";
        if (reefer_over) {
            reefer_breach += 1;
        }
        bool carbon_over = false;
        auto carbon_cap = carbon_budget.find(ship.cargo);
        if (carbon_cap != carbon_budget.end() && ship.has_carbon) {
            carbon_over = ship.carbon_kg > carbon_cap->second;
        }
        const char* carbon_flag = carbon_over ? "breach" : "ok";
        if (carbon_over) {
            carbon_breach += 1;
        }
        int priority = priority_score(
            status, breach, cargo_over, over, missing, congested, reefer_over, carbon_over
        );
        if (priority > top_score
            || (priority == top_score
                && (top_priority.empty() || ship.shipment_id < top_priority))) {
            top_score = priority;
            top_priority = ship.shipment_id;
        }
        if (late > 0) {
            delayed += 1;
        } else {
            on_time += 1;
        }
        rows += 1;
        results.push_back(Eval{
            ship.shipment_id,
            ship.hub_id,
            ship.cargo,
            ship.origin,
            ship.dest,
            ship.via,
            status,
            ship.eta_hours,
            ship.actual_hours,
            ship.dwell_hours,
            ship.has_reefer,
            ship.reefer_c,
            ship.has_carbon,
            ship.carbon_kg,
            hops,
            lane_util,
            priority,
            breach,
            cargo_over,
            over,
            missing,
            congested,
            reefer_over,
            carbon_over,
        });
        if (mode == "run" && !counts_only) {
            std::cout << ship.shipment_id << "  " << found->second.name << "  "
                      << ship.cargo << "  " << status << "  late=" << late
                      << "h  sla=" << sla << "  hops=" << hops
                      << "  missing_hop=" << (missing ? "yes" : "no")
                      << "  dwell=" << ship.dwell_hours
                      << "h  over_dwell=" << (over ? "yes" : "no")
                      << "  cargo_sla=" << cargo_flag
                      << "  congested=" << (congested ? "yes" : "no")
                      << "  lane_util=" << lane_util_label
                      << "  priority=" << priority
                      << "  reefer=" << reefer_flag
                      << "  carbon=" << carbon_flag << "\n";
        }
    }

    if (top_priority.empty()) {
        top_priority = "none";
    }

    if (mode == "schema") {
        std::cout << render_schema(hub_lines, results, unknown, argv[1]);
        return 0;
    }
    if (mode == "validate") {
        std::cout << render_validate(
            hub_lines,
            ship_lines,
            results,
            unknown,
            hubs,
            lanes,
            cargo_sla,
            capacity,
            reefer_limits,
            carbon_budget
        );
        return 0;
    }
    if (mode == "explain") {
        std::cout << render_explain(results, top_priority);
        return 0;
    }
    if (mode == "export") {
        if (export_format == "turtle") {
            std::cout << render_turtle(hubs, results, unknown);
        } else {
            std::cout << render_jsonld(hubs, results, unknown);
        }
        return 0;
    }

    std::string congested_list = "none";
    if (!congested_hubs.empty()) {
        congested_list = congested_hubs[0];
        for (size_t i = 1; i < congested_hubs.size(); ++i) {
            congested_list += "," + congested_hubs[i];
        }
    }

    if (counts_only) {
        std::cout << "rows\t" << rows << "\n";
        std::cout << "on_time\t" << on_time << "\n";
        std::cout << "delayed\t" << delayed << "\n";
        std::cout << "unknown_hub\t" << unknown_hub << "\n";
        std::cout << "sla_breach\t" << sla_breach << "\n";
        std::cout << "missing_hop\t" << missing_hop << "\n";
        std::cout << "over_dwell\t" << over_dwell << "\n";
        std::cout << "ingested\t" << (rows + unknown_hub) << "\n";
        std::cout << "mapped\t" << rows << "\n";
        std::cout << "cargo_breach\t" << cargo_breach << "\n";
        std::cout << "congested_hubs\t" << congested_hubs.size() << "\n";
        std::cout << "reefer_breach\t" << reefer_breach << "\n";
        std::cout << "carbon_breach\t" << carbon_breach << "\n";
        std::cout << "top_priority\t" << top_priority << "\n";
    } else {
        std::cout << "summary ingested=" << (rows + unknown_hub)
                  << " mapped=" << rows
                  << " unknown_hub=" << unknown_hub
                  << " sla_breach=" << sla_breach
                  << " missing_hop=" << missing_hop
                  << " over_dwell=" << over_dwell
                  << " cargo_breach=" << cargo_breach
                  << " congested_hubs=" << congested_list
                  << " reefer_breach=" << reefer_breach
                  << " carbon_breach=" << carbon_breach
                  << " top_priority=" << top_priority << "\n";
    }
    return unknown_hub > 0 ? 1 : 0;
}
