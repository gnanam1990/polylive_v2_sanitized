import zipfile
import os

def create_sanitized_zip(output_filename):
    print(f"Creating backup: {output_filename}")
    
    # Files/Dirs to exclude
    EXCLUDE_DIRS = {'node_modules', '.git', 'venv', '.venv', '__pycache__', '.next', '.idea', '.vscode'}
    EXCLUDE_FILES = {'.env', 'polylive_backup.zip', output_filename}
    
    with zipfile.ZipFile(output_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk('.'):
            # Modify dirs in-place to skip excluded directories
            dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
            
            for file in files:
                if file in EXCLUDE_FILES:
                    print(f"Skipping sensitive/excluded file: {file}")
                    continue
                
                # Double check for .env in subdirectories
                if file == '.env':
                     print(f"Skipping sensitive file in subdir: {os.path.join(root, file)}")
                     continue

                file_path = os.path.join(root, file)
                arcname = os.path.relpath(file_path, '.')
                print(f"Adding: {arcname}")
                zipf.write(file_path, arcname)

    print("Backup complete!")

if __name__ == "__main__":
    create_sanitized_zip('polylive_v2_sanitized.zip')
