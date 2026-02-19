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

function extract_callsigns(string $text): array {
    // Fallback ham-style callsign matcher (best effort).
    preg_match_all('/\b(?:[A-Z]{1,2}\d[A-Z]{1,4}|[A-Z]\d[A-Z]{1,4})\b/i', strtoupper($text), $m);
    $hits = $m[0] ?? [];
    $hits = array_values(array_unique($hits));
    return $hits;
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

$text = trim((string)($data["text"] ?? ""));
$timestamp = trim((string)($data["timestamp"] ?? date("H:i:s")));

if ($text === "") {
    http_response_code(400);
    echo json_encode(["ok" => false, "error" => "missing_text"]);
    exit;
}

$state = load_state($STATE_FILE);

$state["live_lines"][] = [
    "timestamp" => $timestamp,
    "text" => $text,
];

if (count($state["live_lines"]) > $MAX_LIVE_LINES) {
    $state["live_lines"] = array_slice($state["live_lines"], -$MAX_LIVE_LINES);
}

$clientDecoded = normalize_callsign_list($data["decoded_callsigns"] ?? null);
$clientConfirmed = normalize_callsign_list($data["confirmed_callsigns"] ?? null);

if (!empty($clientDecoded) || !empty($clientConfirmed)) {
    $state["decoded_callsigns"] = $clientDecoded;
    $state["confirmed_callsigns"] = $clientConfirmed;

    // Preserve an approximate count map for compatibility/inspection.
    $state["callsign_counts"] = [];
    foreach ($state["decoded_callsigns"] as $call) {
        $state["callsign_counts"][$call] = in_array($call, $state["confirmed_callsigns"], true) ? 2 : 1;
    }

    $decoded = $clientDecoded;
} else {
    // Fallback path for older clients that only send text.
    $decoded = extract_callsigns($text);
    if (!empty($decoded)) {
        $state["decoded_callsigns"] = array_values(
            array_unique(
                array_merge($decoded, $state["decoded_callsigns"])
            )
        );
    }

    foreach ($decoded as $call) {
        $state["callsign_counts"][$call] = (int)($state["callsign_counts"][$call] ?? 0) + 1;
        if ($state["callsign_counts"][$call] >= 2 && !in_array($call, $state["confirmed_callsigns"], true)) {
            array_unshift($state["confirmed_callsigns"], $call);
        }
    }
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
