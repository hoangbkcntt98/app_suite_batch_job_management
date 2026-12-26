// Use only the entrypoint named after its directory, not helper or test modules.
export function packageConfigPath(scriptPath: string): string | undefined {
  const [root, name, file, extra] = scriptPath.split("/");
  if (root === "jobs" && name && !name.startsWith(".") && extra === undefined && file === `${name}.py`) {
    return `jobs/${name}/config.json`;
  }
}
