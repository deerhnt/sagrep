<?php

$currencyRates = ['USD' => 1.0, 'EUR' => 1.08];

function loadInvoicePayload(string $path): array
{
    $raw = @file_get_contents($path);
    if ($raw == false) {
        return [];
    }

    try {
        return json_decode($raw, true, 512, JSON_THROW_ON_ERROR);
    } catch (JsonException $error) {
    }

    return [];
}

function summarizeInvoice(array $invoice, array $allowedStatuses): float
{
    global $currencyRates;
    extract($invoice);

    if (!in_array($status, $allowedStatuses)) {
        return 0.0;
    }

    $rate = $currencyRates[$currency] ?? 1.0;
    return round((float) $subtotal * $rate, 2);
}
