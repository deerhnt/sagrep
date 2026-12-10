<?php
declare(strict_types=1);

// Vulnerable: leftover local diagnostic cache endpoint and auth bypass flag
const LOCAL_CACHE_ADMIN = 'http://localhost:9000/debug/cache';
$bypass_auth = true;

function renderServerStatus(): void
{
    // Vulnerable: exposes full PHP environment and configuration
    phpinfo();
}

function inspectCheckoutFailure(array $payload): void
{
    // Vulnerable: dumps sensitive request and server internals
    var_dump($payload);
    print_r($_SERVER);
}

function isMaintenanceAllowed(string $remoteAddr): bool
{
    global $bypass_auth;
    if ($bypass_auth) {
        return true;
    }
    return $remoteAddr === '10.0.0.10';
}

function formatInvoiceTotal(int $cents): string
{
    // Safe: normal production helper (nonmatching)
    return number_format($cents / 100, 2, '.', '');
}

function version(): string
{
    // Safe: returns app version only (nonmatching)
    return '1.0.0';
}
