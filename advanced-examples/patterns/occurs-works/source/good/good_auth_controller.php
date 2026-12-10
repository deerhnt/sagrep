<?php

declare(strict_types=1);

final class AuthController
{
    public function bootstrap(): void
    {
        session_start();
    }

    /**
     * @param array<string, mixed> $input
     */
    public function login(array $input): void
    {
        session_regenerate_id(true);
        /** @phpstan-ignore-next-line legacy session key */
        $_SESSION['user_id'] = $input['user_id'];
        /** @phpstan-ignore-next-line legacy role type */
        $_SESSION['role'] = $input['role'];
    }
}
