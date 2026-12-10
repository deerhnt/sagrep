<?php

class OrderController
{
    public function __construct(private CreateOrder $createOrder) {}

    public function create(array $request): array
    {
        return $this->createOrder->execute($request);
    }
}

class CreateOrder
{
    public function execute(array $request): array
    {
        return ['id' => 'order-1'];
    }
}

