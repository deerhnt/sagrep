<?php

// @doc: Formats the display name
// test-extends-extensions
function formatInfoMessage(string $name): string
{
    return "Hello, {$name}.";
}

echo formatInfoMessage('PHP');
