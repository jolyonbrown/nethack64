; Regression (Codex review 2026-12-26): a phi of i8 -1 and 1 was classed as both zero- and
; sign-extended; the -1 was then materialised sign-extended and the zext returned 65535.
target datalayout = "e-m:e-p:16:16-i32:16-i64:16-f32:16-f64:16-a:8-n8:16-S16"
target triple = "msp430"

define dso_local i16 @phi_i8_const(i16 noundef %0) {
  %2 = icmp eq i16 %0, 0
  br i1 %2, label %3, label %4

3:
  br label %4

4:
  %5 = phi i8 [ -1, %3 ], [ 1, %1 ]
  %6 = zext i8 %5 to i16
  ret i16 %6
}

define dso_local signext i8 @phi_i8_signed(i16 noundef %0) {
  %2 = icmp eq i16 %0, 0
  br i1 %2, label %3, label %4

3:
  br label %4

4:
  %5 = phi i8 [ -1, %3 ], [ 1, %1 ]
  ret i8 %5
}
