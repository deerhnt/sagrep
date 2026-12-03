<?php
// sample.php - simple code-bloat / maintainability sample for Semgrep rule testing

// [BLOAT 1] Debug var_dump/print_r left in production code
function loadUser($id) {
    var_dump($id);
    return findUserById($id);
}

// [BLOAT 2] Large block of dead, commented-out code
function calculateTotal($items) {
    // $total = 0;
    // foreach ($items as $item) {
    //     $total += $item['price'];
    // }
    // return $total;
    return array_sum(array_column($items, 'price'));
}

// [BLOAT 3] Function with too many parameters
function createOrder($id, $customerName, $customerEmail, $itemId, $itemName, $quantity, $price, $discount) {
    return compact('id', 'customerName', 'customerEmail', 'itemId', 'itemName', 'quantity', 'price', 'discount');
}

// [BLOAT 4] Deeply nested conditionals
function checkAccess($user) {
    if ($user) {
        if ($user['isActive']) {
            if ($user['role'] === 'admin') {
                return true;
            }
        }
    }
    return false;
}

// [BLOAT 5] Redundant boolean comparison
function isEnabled($flag) {
    if ($flag === true) {
        return true;
    }
    return false;
}
?>
