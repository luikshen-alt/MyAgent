import sys
sys.path.insert(0, r"e:\MyAgent")

from tools.command_executor.safety import CommandSafetyChecker
checker = CommandSafetyChecker()

# Test 1: plain delete -> should convert to recycle bin
cmd1 = r"del C:\Users\17111\Desktop\test.txt"
print("Test 1 - plain delete:")
print("  is_delete:", checker.is_delete_command(cmd1))
print("  is_force:", checker.is_force_delete(cmd1))
if not checker.is_force_delete(cmd1):
    converted = checker.convert_to_recycle_bin(cmd1)
    print("  has powershell:", "powershell" in converted)
    print("  has recycle:", "SendToRecycleBin" in converted)
    print("  first 100 chars:", converted[:100])

print()

# Test 2: force delete -> should NOT convert, but safety blocks it
cmd2 = r"del /f /q C:\test.txt"
print("Test 2 - force delete:")
print("  is_delete:", checker.is_delete_command(cmd2))
print("  is_force:", checker.is_force_delete(cmd2))
safe, reason = checker.check(cmd2)
print("  safety check:", safe)
print("  reason:", reason)

print()

# Test 3: non-delete command -> not affected
cmd3 = r"dir C:\Users"
print("Test 3 - dir command:")
print("  is_delete:", checker.is_delete_command(cmd3))
safe, reason = checker.check(cmd3)
print("  safety check:", safe)
