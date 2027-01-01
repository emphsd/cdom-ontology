from pathlib import Path

# Set the path to your repository ('.' means the current directory)
REPO_PATH = Path(".")
VERSION_SUFFIX = "__v0.9.0"
EXTENSIONS = [".trig", ".json", ".ttl", ".py"]

# Set to True to preview changes without actually modifying files
DRY_RUN = False

for ext in EXTENSIONS:
  for versioned_file in REPO_PATH.rglob(f"*{VERSION_SUFFIX}{ext}"):
    # Construct the target filename by removing '__v0.9.0'
    new_name = versioned_file.name.replace(f"{VERSION_SUFFIX}{ext}", ext)
    target_file = versioned_file.with_name(new_name)

    if DRY_RUN:
      if target_file.exists():
        print(f"[DRY RUN] Would delete: {target_file}")
      print(f"[DRY RUN] Would rename: {versioned_file} -> {target_file}")
    else:
      if target_file.exists():
        target_file.unlink()
        print(f"Deleted: {target_file}")

      versioned_file.rename(target_file)
      print(f"Renamed: {versioned_file} -> {target_file}")
