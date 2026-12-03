class RequireOccurs {
  // @require(<2, warning): REQUIRE_SHORT
  tooFew() {
    emit("REQUIRE_SHORT");
  }

  // @require(=0): REQUIRE_ZERO
  requireZero() {
    emit("OTHER");
  }

  // @require(<2): REQUIRE_LIMIT
  requireLimit() {
    emit("REQUIRE_LIMIT");
    emit("REQUIRE_LIMIT");
  }

  // @require(!=2, info): REQUIRE_DIFFERENT
  different() {
    emit("REQUIRE_DIFFERENT");
    emit("REQUIRE_DIFFERENT");
    emit("REQUIRE_DIFFERENT");
  }

  outside() {
    emit("REQUIRE_ZERO");
  }
}
