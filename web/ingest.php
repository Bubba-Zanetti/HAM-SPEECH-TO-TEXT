<?php
declare(strict_types=1);

$SECRET = "***REMOVED***";
$STATE_FILE = __DIR__ . "/stream_state.json";
$MAX_LIVE_LINES = 300;

header("Content-Type: application/json");
header("Cache-Control: no-store, no-cache, must-revalidate, max-age=0");

if ($_SERVER["REQUEST_METHOD"] !== "POST") {
    http_response_code(405);
    echo json_encode(["ok" => false, "error" => "method_not_allowed"]);
    exit;
}

function get_request_payload(): array {
    $raw = file_get_contents("php://input");
    $json = json_decode($raw ?: "", true);
    if (is_array($json)) {
        return $json;
    }
    return $_POST;
}

function normalize_corrections($value): array {
    if (is_string($value)) {
        $decoded = json_decode($value, true);
        if (is_array($decoded)) {
            $value = $decoded;
        } else {
            $value = [];
        }
    }

    if (!is_array($value)) {
        return [];
    }

    $out = [];
    foreach ($value as $row) {
        if (!is_array($row)) {
            continue;
        }
        $lineId = trim((string)($row["line_id"] ?? ""));
        $speaker = trim((string)($row["speaker_id"] ?? ""));
        if ($lineId === "" || $speaker === "") {
            continue;
        }
        $out[] = [
            "line_id" => $lineId,
            "speaker_id" => $speaker,
        ];
    }
    return $out;
}

function normalize_callsign_list($value): array {
    if (is_string($value)) {
        $decoded = json_decode($value, true);
        if (is_array($decoded)) {
            $value = $decoded;
        } else {
            $value = [];
        }
    }

    if (!is_array($value)) {
        return [];
    }

    $out = [];
    foreach ($value as $item) {
        $call = strtoupper(trim((string)$item));
        if ($call !== "") {
            $out[] = $call;
        }
    }

    return array_values(array_unique($out));
}

function load_state(string $file): array {
    if (!file_exists($file)) {
        return [
            "live_lines" => [],
            "decoded_callsigns" => [],
            "confirmed_callsigns" => [],
            "callsign_counts" => [],
            "updated_unix" => time(),
        ];
    }

    $data = json_decode((string)file_get_contents($file), true);
    if (!is_array($data)) {
        return [
            "live_lines" => [],
            "decoded_callsigns" => [],
            "confirmed_callsigns" => [],
            "callsign_counts" => [],
            "updated_unix" => time(),
        ];
    }

    if (!isset($data["live_lines"]) || !is_array($data["live_lines"])) {
        $data["live_lines"] = [];
    }
    if (!isset($data["decoded_callsigns"]) || !is_array($data["decoded_callsigns"])) {
        $data["decoded_callsigns"] = [];
    }
    if (!isset($data["confirmed_callsigns"]) || !is_array($data["confirmed_callsigns"])) {
        $data["confirmed_callsigns"] = [];
    }
    if (!isset($data["callsign_counts"]) || !is_array($data["callsign_counts"])) {
        $data["callsign_counts"] = [];
    }
    return $data;
}

$data = get_request_payload();

if (($data["key"] ?? "") !== $SECRET) {
    http_response_code(403);
    echo json_encode(["ok" => false, "error" => "forbidden"]);
    exit;
}

$mode = trim((string)($data["mode"] ?? ""));
$state = load_state($STATE_FILE);

if ($mode === "speaker_corrections") {
    $corrections = normalize_corrections($data["speaker_corrections"] ?? null);
    $byId = [];
    foreach ($state["live_lines"] as $idx => $line) {
        $lineId = (string)($line["line_id"] ?? "");
        if ($lineId !== "") {
            $byId[$lineId] = $idx;
        }
    }

    $applied = 0;
    foreach ($corrections as $row) {
        $lineId = $row["line_id"];
        if (!array_key_exists($lineId, $byId)) {
            continue;
        }
        $idx = $byId[$lineId];
        $state["live_lines"][$idx]["speaker_id"] = $row["speaker_id"];
        $applied++;
    }

    $state["updated_unix"] = time();
    file_put_contents(
        $STATE_FILE,
        json_encode($state, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE),
        LOCK_EX
    );

    echo json_encode([
        "ok" => true,
        "applied" => $applied,
        "updated_unix" => $state["updated_unix"],
    ]);
    exit;
}

$text = trim((string)($data["text"] ?? ""));
$speakerId = trim((string)($data["speaker_id"] ?? ""));
$lineId = trim((string)($data["line_id"] ?? ""));
$timestamp = trim((string)($data["timestamp"] ?? date("H:i:s")));

if ($text === "") {
    http_response_code(400);
    echo json_encode(["ok" => false, "error" => "missing_text"]);
    exit;
}

$state["live_lines"][] = [
    "line_id" => $lineId !== "" ? $lineId : uniqid("line_", true),
    "timestamp" => $timestamp,
    "text" => $text,
    "speaker_id" => $speakerId,
];

if (count($state["live_lines"]) > $MAX_LIVE_LINES) {
    $state["live_lines"] = array_slice($state["live_lines"], -$MAX_LIVE_LINES);
}

$decoded = normalize_callsign_list($data["decoded_callsigns"] ?? null);
$confirmed = normalize_callsign_list($data["confirmed_callsigns"] ?? null);

$state["decoded_callsigns"] = $decoded;
$state["confirmed_callsigns"] = $confirmed;

// Preserve an approximate count map for compatibility/inspection.
$state["callsign_counts"] = [];
foreach ($state["decoded_callsigns"] as $call) {
    $state["callsign_counts"][$call] = in_array($call, $state["confirmed_callsigns"], true) ? 2 : 1;
}

$state["updated_unix"] = time();

file_put_contents(
    $STATE_FILE,
    json_encode($state, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE),
    LOCK_EX
);

echo json_encode([
    "ok" => true,
    "decoded_found" => $decoded,
    "updated_unix" => $state["updated_unix"],
]);
