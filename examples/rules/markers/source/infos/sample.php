<?php

// @doc: Formats the display name
function formatInfoMessage(string $name): string
{
    return "Hello, {$name}.";
}

echo formatInfoMessage('PHP');
