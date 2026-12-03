<?php

// These directives demonstrate source-file correlation with the matching
// directive in advanced-directive-cases.php.
// @fire: second-file
$fireValue = "second-file";

// @require: second-file-missing
$requireValue = "present";

// @deny: second-file-present
$denyValue = "second-file-present";