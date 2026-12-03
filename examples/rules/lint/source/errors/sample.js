// sample.js - simple code-bloat / maintainability sample for Semgrep rule testing

// [BLOAT 1] Debug console.log left in production code
function loadUser(id) {
  console.log("loadUser called with", id);
  return fetchUser(id);
}

// [BLOAT 2] Large block of dead, commented-out code
function calculateTotal(items) {
  // const total = items.reduce((sum, item) => sum + item.price, 0);
  // if (total > 100) {
  //   return total * 0.9;
  // }
  // return total;
  return items.reduce((sum, item) => sum + item.price, 0);
}

// [BLOAT 3] Function with too many parameters
function createOrder(id, customerName, customerEmail, itemId, itemName, quantity, price, discount) {
  return { id, customerName, customerEmail, itemId, itemName, quantity, price, discount };
}

// [BLOAT 4] Deeply nested conditionals (hard to read/maintain)
function checkAccess(user) {
  if (user) {
    if (user.isActive) {
      if (user.role === "admin") {
        return true;
      }
    }
  }
  return false;
}

// [BLOAT 5] Redundant boolean comparison
function isEnabled(flag) {
  if (flag === true) {
    return true;
  }
  return false;
}

module.exports = { loadUser, calculateTotal, createOrder, checkAccess, isEnabled };
