<?php

declare(strict_types=1);

final class TokenVerifier
{
    public function verify(string $expected, string $provided): bool
    {
        return hash_equals($expected, $provided);
    }
}
