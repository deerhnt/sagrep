<?php
declare(strict_types=1);

final class InvoiceProcessor
{
    /** @param array<string, float> $currencyRates */
    public function __construct(private readonly array $currencyRates)
    {
    }

    /** @return array<string, mixed> */
    public function loadPayload(string $path): array
    {
        if (!is_readable($path)) {
            throw new RuntimeException("Invoice file is not readable: {$path}");
        }

        $raw = file_get_contents($path);
        if ($raw === false) {
            throw new RuntimeException("Failed to read invoice file: {$path}");
        }

        try {
            $decoded = json_decode($raw, true, 512, JSON_THROW_ON_ERROR);
        } catch (JsonException $error) {
            throw new RuntimeException("Invalid invoice JSON in {$path}", 0, $error);
        }

        if (!is_array($decoded)) {
            throw new RuntimeException("Invoice payload must decode to an array: {$path}");
        }

        return $decoded;
    }

    /**
     * @param array<string, mixed> $invoice
     * @param list<string> $allowedStatuses
     */
    public function summarize(array $invoice, array $allowedStatuses): float
    {
        $status = (string) ($invoice['status'] ?? '');
        if (!in_array($status, $allowedStatuses, true)) {
            return 0.0;
        }

        $currency = (string) ($invoice['currency'] ?? 'USD');
        $subtotal = (float) ($invoice['subtotal'] ?? 0.0);
        $rate = $this->currencyRates[$currency] ?? 1.0;

        return round($subtotal * $rate, 2);
    }
}
