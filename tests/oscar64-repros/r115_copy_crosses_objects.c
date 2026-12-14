/* OSCAR64 REPRO r115 - an indexed copy crosses into another object.
 * Expected out[2] = bytes[2] = 0 (exit 0). Actual 0x56 (exit 1) at
 * native -Os: the copy loop reads all three bytes from str.
 * Found in sq7d's tty_add_menu__invoke: the byte after the string
 * pointer becomes the menu item's preselected flag. Volatile does not
 * help. Workaround: keep the separate byte at a different offset.
 * FLAGS: -n -Os -e
 */
volatile unsigned str[2];
volatile unsigned char bytes[3];
volatile unsigned char out[3];

__noinline void copy(void)
{
    out[0] = str[0];
    out[1] = str[0] >> 8;
    out[2] = bytes[2];
}

int main(void)
{
    str[0] = 0x1234;
    str[1] = 0x56;
    bytes[2] = 0;
    copy();
    return out[2] != 0;
}
