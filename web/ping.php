<?php
header("Content-Type: application/json");
echo json_encode(["ok"=>true,"method"=>$_SERVER["REQUEST_METHOD"],"time"=>date("c")]);
