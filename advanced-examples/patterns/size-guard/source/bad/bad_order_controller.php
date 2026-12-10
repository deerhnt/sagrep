<?php

class FatOrderController
{
    public function create(array $request): array
    {
        $customer = $request['customer'];
        $items = $request['items'];
        $address = $request['address'];
        $this->validateCustomer($customer);
        $this->validateItems($items);
        $this->validateAddress($address);
        $this->reserveInventory($items);
        $amount = $this->calculateTotal($items);
        $tax = $this->calculateTax($amount, $address);
        $payment = $this->charge($customer, $amount + $tax);
        $order = $this->persist($customer, $items, $payment);
        $this->publishCreated($order);
        $this->sendConfirmation($customer, $order);
        return $order;
    }

    public function validateCustomer(array $customer): bool { return (bool) $customer; }
    public function validateItems(array $items): bool { return count($items) > 0; }
    public function validateAddress(array $address): bool { return (bool) $address; }
    public function reserveInventory(array $items): void {}
    public function calculateTotal(array $items): float { return 100.0; }
    public function calculateTax(float $amount, array $address): float { return $amount * 0.1; }
    public function charge(array $customer, float $amount): float { return $amount; }
    public function persist(array $customer, array $items, float $payment): array { return ['id' => 'order-1']; }
    public function publishCreated(array $order): void {}
    public function sendConfirmation(array $customer, array $order): void {}
}

