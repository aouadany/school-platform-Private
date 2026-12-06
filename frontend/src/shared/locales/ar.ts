// Arabic (ar) translation bundle — RTL.
//
// Prepared, not reviewed: i18next falls back to English (fallbackLng: "en") for any missing key, so
// registering `ar` enables the RTL `dir` switch WITHOUT shipping unreviewed machine translation.
// Do NOT use empty-string values (i18next treats "" as a real translation and will NOT fall back —
// omit the key instead).
//
// Status: the strings below are pending native-speaker review before Arabic is offered to schools.
export const ar: Record<string, unknown> = {
  theme: {
    label: "المظهر",
    dark: "داكن",
    light: "فاتح",
  },
  language: { label: "اللغة", preview: "تجريبي" },
  dialog: { close: "إغلاق" },
  common: { loading: "جارٍ التحميل…", saving: "جارٍ الحفظ…" },
  roles: {
    owner: "المالك",
    school_admin: "مدير المدرسة",
    coordinator: "المنسّق",
    teacher: "معلّم",
    student: "طالب",
    parent: "ولي أمر",
    none: "لا دور بعد",
  },
  home: { welcome: "مرحبًا، {{name}}" },
  auth: {
    signOut: "تسجيل الخروج",
    showPassword: "إظهار كلمة المرور",
    hidePassword: "إخفاء كلمة المرور",
    login: {
      title: "تسجيل الدخول",
      ident: "البريد الإلكتروني أو اسم المستخدم",
      password: "كلمة المرور",
      submit: "دخول",
    },
  },
  account: {
    title: "حسابي",
    firstName: "الاسم الأول",
    lastName: "اسم العائلة",
    email: "البريد الإلكتروني",
    username: "اسم المستخدم",
    role: "الدور",
    save: "حفظ",
    password: { title: "تغيير كلمة المرور", current: "كلمة المرور الحالية", again: "أعد كتابة كلمة المرور الجديدة" },
  },
  admin: { users: { title: "المستخدمون", search: "بحث", name: "الاسم", status: "الحالة" } },
};
