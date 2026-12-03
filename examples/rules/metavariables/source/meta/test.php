<?php
$name = fetchInput();
echo $name;

$safe = fetchInput();
echo htmlspecialchars($safe);
