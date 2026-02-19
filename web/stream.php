<?php
declare(strict_types=1);

$STATE_FILE = __DIR__ . "/stream_state.json";

header("Content-Type: application/json");
header("Cache-Control: no-store, no-cache, must-revalidate, max-age=0");

if (file_exists($STATE_FILE)) {
    readfile($STATE_FILE);
    exit;
}

echo json_encode([
    "live_lines" => [],
    "decoded_callsigns" => [],
    "confirmed_callsigns" => [],
    "updated_unix" => time(),
]);

