<?php
declare(strict_types=1);

// Safe static include (nonmatching)
require_once __DIR__ . '/bootstrap.php';

// Vulnerable: dynamic file inclusion from request input
include $_GET['page'];

function loadAdminModule(): void
{
    // Vulnerable: parenthesized dynamic require_once from POST input
    require_once($_POST['module']);
}

function searchUsers(PDO $pdo, string $username): array
{
    // Vulnerable: variable interpolation in SQL query
    $stmt = $pdo->query("SELECT id, email FROM users WHERE username = '$username'");
    return $stmt->fetchAll();
}

function purgeSessionLegacy(mysqli $conn, string $token): void
{
    // Vulnerable: mysqli_query with interpolated variable
    mysqli_query($conn, "DELETE FROM sessions WHERE token = '{$token}'");
}

function findUserSafe(PDO $pdo, int $id): ?array
{
    // Safe: parameterized prepared statement (nonmatching)
    $stmt = $pdo->prepare('SELECT id, email FROM users WHERE id = :id');
    $stmt->execute([':id' => $id]);
    return $stmt->fetch() ?: null;
}

function renderGreeting(): void
{
    // Vulnerable: unescaped request input in HTML output
    echo $_GET['name'];
    echo $_POST['comment'];
    // Safe: static literal output (nonmatching)
    echo 'Welcome back';
}

function verifyLegacyLogin(string $password, string $expected, string $resetToken): bool
{
    // Vulnerable: weak hash algorithms
    $legacyToken = sha1($resetToken);
    return md5($password) === $expected && $legacyToken !== '';
}

function computeChecksumSafe(string $payload): string
{
    // Safe: SHA-256 digest (nonmatching)
    return hash('sha256', $payload);
}

function loadPreferences(string $rawCookie): mixed
{
    // Vulnerable: unsafe PHP deserialization
    return unserialize($rawCookie);
}

function evaluateFormula(string $expr): mixed
{
    // Commented call should not match AST rule: eval($expr);
    return eval($expr);
}

function exportArchive(string $targetDir): string|false
{
    // Vulnerable: shell command execution
    system('ls -la ' . $_GET['dir']);
    return shell_exec('tar -czf /tmp/out.tar.gz ' . $targetDir);
}
