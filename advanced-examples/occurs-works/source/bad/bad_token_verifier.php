<?php

final class TokenVerifier
{
    public function verify(string $expected, string $provided): bool
    {
        return $expected === $provided;
    }
}
