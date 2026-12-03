/** ID-910 file doc comment */
// ID-900 comment at file level
const GLOBAL_TEXT = "ID-001";

class UserService {
  /** ID-911 class doc comment */
  // ID-901 comment in class
  static CLASS_TEXT = "none";

  fetch(id) {
    /** ID-912 method doc comment */
    // ID-902 comment in method
    return "ID-101 // ID-102"; // ID-903 trailing comment
  }

  delete(id) {
    return "none";
  }
}

class OrderService {
  fetch(id) {
    return "ID-201";
  }
}

function helper() {
  return "ID-301";
}
