class DenyOccurs {
  // @deny(=5): DENY_FIVE
  five() {
    emit("DENY_FIVE");
    emit("DENY_FIVE");
    emit("DENY_FIVE");
    emit("DENY_FIVE");
    emit("DENY_FIVE");
  }

  // @deny(>=3): DENY_LIMIT
  denyLimit() {
    emit("DENY_LIMIT");
    emit("DENY_LIMIT");
  }

  // @deny(=0, info): DENY_ZERO
  denyZero() {
    emit("OTHER");
  }

  // @deny(>=2, <=3, info): DENY_BOUNDS
  bounds() {
    emit("DENY_BOUNDS");
    emit("DENY_BOUNDS");
    emit("DENY_BOUNDS");
  }

  outside() {
    emit("DENY_FIVE");
    emit("DENY_LIMIT");
    emit("DENY_ZERO");
  }
}
