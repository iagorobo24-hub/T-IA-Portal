using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using Siemens.Collaboration.Net;
using System.Text.Json;

namespace TiaClaude.OpennessCli
{
    internal static class Program
    {
        private static Assembly _engAsm;
        private static object _tiaPortalInstance = null;
        private static object _project = null;
        private static string _projectPath = null;

        [STAThread]
        private static int Main(string[] args)
        {
            if (args.Length == 0)
            {
                Console.Error.WriteLine("Usage: TiaClaude.OpennessCli <command> [args...]");
                Console.Error.WriteLine("Commands:");
                Console.Error.WriteLine("  connect-isolated");
                Console.Error.WriteLine("  open-project <path>");
                Console.Error.WriteLine("  attach-to-open-project <projectName>");
                Console.Error.WriteLine("  create-instance-db <softwarePath> <dbName> <fbName> [dbNumber]");
                Console.Error.WriteLine("  create-tag <softwarePath> <tagTableName> <tagName> <dataTypeName> <logicalAddress>");
                Console.Error.WriteLine("  delete-tag <softwarePath> <tagTableName> <tagName>");
                Console.Error.WriteLine("  get-tag-info <softwarePath> <tagTableName> <tagName>");
                Console.Error.WriteLine("  get-tag-table <softwarePath> <tagTableName>");
                Console.Error.WriteLine("  get-blocks <softwarePath>");
                Console.Error.WriteLine("  compile <softwarePath>");
                Console.Error.WriteLine("  save-project");
                Console.Error.WriteLine("  disconnect");
                return 1;
            }

            // Support multiple commands in one invocation: cmd1 arg1 arg2 -- cmd2 arg1 -- cmd3 ...
            // Also supports single command: cmd arg1 arg2 ...
            var cmdList = new List<(string name, string[] args)>();
            var currentArgs = new List<string>();
            string currentName = null;
            bool hasSeparator = false;

            for (int i = 0; i < args.Length; i++)
            {
                if (args[i] == "--")
                {
                    hasSeparator = true;
                    if (currentName != null)
                    {
                        cmdList.Add((currentName, currentArgs.ToArray()));
                        currentName = null;
                        currentArgs = new List<string>();
                    }
                }
                else if (currentName == null)
                {
                    currentName = args[i].ToLowerInvariant();
                }
                else
                {
                    currentArgs.Add(args[i]);
                }
            }
            if (currentName != null)
            {
                cmdList.Add((currentName, currentArgs.ToArray()));
            }

            int resultCode = 0;
            try
            {
                foreach (var (cmdName, cmdArgs) in cmdList)
                {
                    Console.WriteLine($">>> Executing: {cmdName} {string.Join(" ", cmdArgs)}");
                    int rc = ExecuteCommand(cmdName, cmdArgs);
                    if (rc != 0)
                    {
                        resultCode = rc;
                        break;
                    }
                }
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine($"FATAL: {ex.Message}");
                if (ex.InnerException != null)
                    Console.Error.WriteLine($"INNER: {ex.InnerException.Message}");
                resultCode = 1;
            }

            return resultCode;
        }

        private static int ExecuteCommand(string command, string[] cmdArgs)
        {
            switch (command)
            {
                case "connect-isolated": return CmdConnectIsolated();
                case "attach-to-open-project":
                    return CmdAttachToOpenProject(cmdArgs.Length > 0 ? cmdArgs[0] : null);
                case "open-project":
                    return CmdOpenProject(cmdArgs.Length > 0 ? cmdArgs[0] : null);
                case "create-instance-db":
                    return CmdCreateInstanceDb(cmdArgs.Length > 0 ? cmdArgs[0] : null,
                        cmdArgs.Length > 1 ? cmdArgs[1] : null,
                        cmdArgs.Length > 2 ? cmdArgs[2] : null,
                        cmdArgs.Length > 3 ? int.Parse(cmdArgs[3]) : -1);
                case "create-tag":
                    return CmdCreateTag(cmdArgs.Length > 0 ? cmdArgs[0] : null,
                        cmdArgs.Length > 1 ? cmdArgs[1] : null,
                        cmdArgs.Length > 2 ? cmdArgs[2] : null,
                        cmdArgs.Length > 3 ? cmdArgs[3] : null,
                        cmdArgs.Length > 4 ? cmdArgs[4] : null);
                case "delete-tag":
                    return CmdDeleteTag(cmdArgs.Length > 0 ? cmdArgs[0] : null,
                        cmdArgs.Length > 1 ? cmdArgs[1] : null,
                        cmdArgs.Length > 2 ? cmdArgs[2] : null);
                case "get-tag-info":
                    return CmdGetTagInfo(cmdArgs.Length > 0 ? cmdArgs[0] : null,
                        cmdArgs.Length > 1 ? cmdArgs[1] : null,
                        cmdArgs.Length > 2 ? cmdArgs[2] : null);
                case "get-tag-table":
                    return CmdGetTagTable(cmdArgs.Length > 0 ? cmdArgs[0] : null,
                        cmdArgs.Length > 1 ? cmdArgs[1] : null);
                case "get-blocks":
                    return CmdGetBlocks(cmdArgs.Length > 0 ? cmdArgs[0] : null);
                case "compile":
                    return CmdCompile(cmdArgs.Length > 0 ? cmdArgs[0] : null);
                case "save-project":
                    return CmdSaveProject();
                case "disconnect":
                    return CmdDisconnect();
                default:
                    Console.Error.WriteLine($"Unknown command: {command}");
                    return 1;
            }
        }

        private static void EnsureOpenness()
        {
            // Direct C# call to Openness API
            Api.Global.Openness().Initialize(tiaMajorVersion: 20);

            // Load Siemens.Engineering.dll from the output directory
            var engPath = Path.Combine(AppContext.BaseDirectory, "Siemens.Engineering.dll");
            _engAsm = Assembly.LoadFrom(engPath);
            if (_engAsm == null) throw new Exception("Failed to load Siemens.Engineering");
        }

        private static dynamic GetPlcSoftware(string softwarePath)
        {
            if (_project == null) throw new Exception("No project open");

            // Try PlcSoftwareComposition first (direct access)
            var plcSwCompProp = _project.GetType().GetProperty("PlcSoftwareComposition");
            if (plcSwCompProp != null)
            {
                var plcSwComp = plcSwCompProp.GetValue(_project) as System.Collections.IEnumerable;
                if (plcSwComp != null)
                {
                    foreach (var sw in plcSwComp)
                    {
                        var swNameProp = sw.GetType().GetProperty("Name");
                        var swName = swNameProp.GetValue(sw)?.ToString();
                        Console.WriteLine($"DEBUG PlcSoftwareComposition: {swName}");
                        if (swName == softwarePath) return sw;
                    }
                }
            }

            // Fall back to device hierarchy
            var devicesProp = _project.GetType().GetProperty("Devices");
            var devices = devicesProp.GetValue(_project) as System.Collections.IEnumerable;

            foreach (var device in devices)
            {
                var found = FindPlcSoftwareRecursive(device, softwarePath);
                if (found != null) return found;
            }
            throw new Exception($"Device '{softwarePath}' not found");
        }

        private static dynamic FindPlcSoftwareRecursive(object parent, string softwarePath)
        {
            // Check PlcSoftware on this item directly
            var plcSwProp = parent.GetType().GetProperty("PlcSoftware");
            if (plcSwProp != null)
            {
                var plcSw = plcSwProp.GetValue(parent);
                if (plcSw != null)
                {
                    // Verify the software name matches
                    var swNameProp = plcSw.GetType().GetProperty("Name");
                    if (swNameProp != null)
                    {
                        var swName = swNameProp.GetValue(plcSw)?.ToString();
                        if (swName == softwarePath) return plcSw;
                    }
                }
            }

            // Recurse into child DeviceItems
            var deviceItemsProp = parent.GetType().GetProperty("DeviceItems");
            var deviceItems = deviceItemsProp.GetValue(parent) as System.Collections.IEnumerable;
            if (deviceItems == null) return null;

            foreach (var item in deviceItems)
            {
                var result = FindPlcSoftwareRecursive(item, softwarePath);
                if (result != null) return result;
            }
            return null;
        }

        private static int CmdConnectIsolated()
        {
            EnsureOpenness();
            var createProcessMethod = _engAsm.GetType("Siemens.Engineering.TiaPortal").GetMethod("CreateProcess");
            _tiaPortalInstance = createProcessMethod.Invoke(null, null);
            Console.WriteLine("Connected to isolated TIA Portal.");
            return 0;
        }

        private static int CmdAttachToOpenProject(string projectName)
        {
            EnsureOpenness();
            var getProcessesMethod = _engAsm.GetType("Siemens.Engineering.TiaPortal").GetMethod("GetProcesses");
            var processes = getProcessesMethod.Invoke(null, null) as System.Collections.IEnumerable;

            foreach (var proc in processes)
            {
                var ppProp = proc.GetType().GetProperty("ProjectPath");
                var pp = ppProp.GetValue(proc) as FileInfo;
                Console.WriteLine($"Found process: projectPath={(pp != null ? pp.FullName : "null")}, name={(pp != null ? pp.Name : "null")}");
                if (pp != null && (pp.Name == projectName || pp.Name == projectName + ".ap20"))
                {
                    var attachMethod = proc.GetType().GetMethod("Attach");
                    _tiaPortalInstance = attachMethod.Invoke(proc, null);
                    Console.WriteLine($"Attached to '{projectName}'.");

                    // Get the open project from TiaPortal
                    var projectsProp = _tiaPortalInstance.GetType().GetProperty("Projects");
                    var projects = projectsProp.GetValue(_tiaPortalInstance) as System.Collections.IEnumerable;
                    foreach (var p in projects)
                    {
                        var pNameProp = p.GetType().GetProperty("Name");
                        if (pNameProp.GetValue(p).ToString() == projectName)
                        {
                            _project = p;
                            _projectPath = pp.FullName;
                            Console.WriteLine($"Project '{projectName}' opened.");
                            return 0;
                        }
                    }
                    throw new Exception($"Project '{projectName}' found but not accessible.");
                }
            }
            throw new Exception($"Project '{projectName}' not found open.");
        }

        private static int CmdOpenProject(string path)
        {
            if (_tiaPortalInstance == null) throw new Exception("Not connected");
            var projectPath = new FileInfo(path);
            if (!projectPath.Exists) throw new Exception($"Project not found: {path}");
            var openMethod = _tiaPortalInstance.GetType().GetMethod("OpenProject");
            _project = openMethod.Invoke(_tiaPortalInstance, new object[] { projectPath });
            _projectPath = path;
            Console.WriteLine($"Project opened: {path}");
            return 0;
        }

        private static int CmdCreateInstanceDb(string softwarePath, string dbName, string fbName, int dbNumber)
        {
            Console.WriteLine($"DEBUG: GetPlcSoftware({softwarePath})...");
            dynamic plcSoftware = GetPlcSoftware(softwarePath);
            Console.WriteLine($"DEBUG: plcSoftware={plcSoftware}");
            Console.WriteLine($"DEBUG: plcSoftware.BlockGroup...");
            dynamic blockGroup = plcSoftware.BlockGroup;
            Console.WriteLine($"DEBUG: blockGroup={blockGroup}");
            Console.WriteLine($"DEBUG: blockGroup.Blocks...");
            dynamic blocks = blockGroup.Blocks;
            Console.WriteLine($"DEBUG: blocks={blocks}");

            // Find FB
            dynamic fbBlock = null;
            foreach (var b in blocks)
            {
                string name = b.Name.ToString();
                string typeName = b.TypeName?.ToString();
                if (name == fbName && (typeName == "FB" || typeName == "FunctionBlock"))
                {
                    fbBlock = b; break;
                }
            }
            if (fbBlock == null) throw new Exception($"FB '{fbName}' not found");

            // Check existing
            foreach (var b in blocks)
            {
                var name = b.GetType().GetProperty("Name").GetValue(b).ToString();
                if (name == dbName) throw new Exception($"DB '{dbName}' already exists");
            }

            var blocksType = blocks.GetType();
            var createMethod = blocksType.GetMethod("CreateInstanceDB");
            if (createMethod == null)
                throw new Exception("CreateInstanceDB method not found on block collection");

            object newDb;
            if (dbNumber >= 0)
                newDb = createMethod.Invoke(blocks, new object[] { dbName, true, dbNumber, fbBlock });
            else
                newDb = createMethod.Invoke(blocks, new object[] { dbName, true, fbBlock });

            Console.WriteLine($"Instance DB '{dbName}' created for FB '{fbName}'.");
            return 0;
        }

        private static int CmdCreateTag(string softwarePath, string tagTableName, string tagName, string dataTypeName, string logicalAddress)
        {
            var plcSoftware = GetPlcSoftware(softwarePath);
            dynamic tagTableComp = plcSoftware.TagTableComposition;

            dynamic tagTable;
            try
            {
                var indexer = tagTableComp.GetType().GetProperty("Item");
                tagTable = indexer.GetValue(tagTableComp, new object[] { tagTableName });
            }
            catch
            {
                var createMethod = tagTableComp.GetType().GetMethod("Create");
                tagTable = createMethod.Invoke(tagTableComp, new object[] { tagTableName });
            }

            dynamic tags = tagTable.Tags;
            foreach (var t in tags)
            {
                if (t.GetType().GetProperty("Name").GetValue(t).ToString() == tagName)
                    throw new Exception($"Tag '{tagName}' already exists");
            }

            dynamic dataTypes = tagTableComp.DataTypes;
            object dataType = null;
            foreach (var dt in dataTypes)
            {
                if (dt.GetType().GetProperty("Name").GetValue(dt).ToString() == dataTypeName)
                {
                    dataType = dt; break;
                }
            }
            if (dataType == null) throw new Exception($"Data type '{dataTypeName}' not found");

            var tagsCreateMethod = tags.GetType().GetMethod("Create");
            tagsCreateMethod.Invoke(tags, new object[] { tagName, dataType, logicalAddress });

            Console.WriteLine($"Tag '{tagName}' created.");
            return 0;
        }

        private static int CmdDeleteTag(string softwarePath, string tagTableName, string tagName)
        {
            var plcSoftware = GetPlcSoftware(softwarePath);
            dynamic tagTableComp = plcSoftware.TagTableComposition;
            var indexer = tagTableComp.GetType().GetProperty("Item");
            dynamic tagTable = indexer.GetValue(tagTableComp, new object[] { tagTableName });

            dynamic tags = tagTable.Tags;
            object tag = null;
            foreach (var t in tags)
            {
                if (t.GetType().GetProperty("Name").GetValue(t).ToString() == tagName)
                {
                    tag = t; break;
                }
            }
            if (tag == null) throw new Exception($"Tag '{tagName}' not found");

            var deleteMethod = tag.GetType().GetMethod("Delete");
            deleteMethod.Invoke(tag, null);
            Console.WriteLine($"Tag '{tagName}' deleted.");
            return 0;
        }

        private static int CmdGetTagInfo(string softwarePath, string tagTableName, string tagName)
        {
            var plcSoftware = GetPlcSoftware(softwarePath);
            dynamic tagTableComp = plcSoftware.TagTableComposition;
            var indexer = tagTableComp.GetType().GetProperty("Item");
            dynamic tagTable = indexer.GetValue(tagTableComp, new object[] { tagTableName });

            dynamic tags = tagTable.Tags;
            object tag = null;
            foreach (var t in tags)
            {
                if (t.GetType().GetProperty("Name").GetValue(t).ToString() == tagName)
                {
                    tag = t; break;
                }
            }
            if (tag == null) throw new Exception($"Tag '{tagName}' not found");

            dynamic tagDyn = tag;
            dynamic dataTypeObj = tagDyn.DataType;
            string dataTypeName = dataTypeObj?.GetType().GetProperty("Name")?.GetValue(dataTypeObj)?.ToString() ?? "Unknown";

            dynamic logicalAddressObj = tagDyn.LogicalAddress;
            string logicalAddressStr = logicalAddressObj?.ToString() ?? "N/A";

            var info = new Dictionary<string, object>
            {
                ["name"] = tagName,
                ["dataType"] = dataTypeName,
                ["logicalAddress"] = logicalAddressStr,
                ["isSafety"] = tag.GetType().GetProperty("IsSafety")?.GetValue(tag),
            };
            Console.WriteLine(JsonSerializer.Serialize(info));
            return 0;
        }

        private static int CmdGetTagTable(string softwarePath, string tagTableName)
        {
            var plcSoftware = GetPlcSoftware(softwarePath);
            dynamic tagTableComp = plcSoftware.TagTableComposition;
            var indexer = tagTableComp.GetType().GetProperty("Item");
            dynamic tagTable = indexer.GetValue(tagTableComp, new object[] { tagTableName });

            dynamic tags = tagTable.Tags;

            var list = new List<Dictionary<string, object>>();
            foreach (var t in tags)
            {
                list.Add(new Dictionary<string, object>
                {
                    ["name"] = t.GetType().GetProperty("Name").GetValue(t),
                    ["dataType"] = t.GetType().GetProperty("DataType").GetValue(t)?.GetType().GetProperty("Name").GetValue(t.GetType().GetProperty("DataType").GetValue(t)),
                    ["logicalAddress"] = t.GetType().GetProperty("LogicalAddress").GetValue(t)?.ToString() ?? "N/A",
                    ["isSafety"] = t.GetType().GetProperty("IsSafety")?.GetValue(t),
                });
            }
            Console.WriteLine(JsonSerializer.Serialize(list));
            return 0;
        }

        private static int CmdGetBlocks(string softwarePath)
        {
            var plcSoftware = GetPlcSoftware(softwarePath);
            dynamic blockGroup = plcSoftware.BlockGroup;
            dynamic blocks = blockGroup.Blocks;

            var list = new List<Dictionary<string, object>>();
            foreach (var b in blocks)
            {
                list.Add(new Dictionary<string, object>
                {
                    ["name"] = b.GetType().GetProperty("Name").GetValue(b),
                    ["typeName"] = b.GetType().GetProperty("TypeName")?.GetValue(b),
                    ["language"] = b.GetType().GetProperty("ProgrammingLanguage").GetValue(b),
                    ["consistent"] = b.GetType().GetProperty("IsConsistent").GetValue(b),
                });
            }
            Console.WriteLine(JsonSerializer.Serialize(list));
            return 0;
        }

        private static int CmdCompile(string softwarePath)
        {
            var plcSoftware = GetPlcSoftware(softwarePath);
            var compileMethod = plcSoftware.GetType().GetMethod("Compile");
            var result = compileMethod.Invoke(plcSoftware, null);
            var errors = result.GetType().GetProperty("ErrorCount").GetValue(result);
            var warnings = result.GetType().GetProperty("WarningCount").GetValue(result);
            Console.WriteLine($"Compile: errors={errors}, warnings={warnings}");
            return 0;
        }

        private static int CmdSaveProject()
        {
            if (_project == null) throw new Exception("No project open");
            var saveMethod = _project.GetType().GetMethod("Save");
            saveMethod.Invoke(_project, null);
            Console.WriteLine("Project saved.");
            return 0;
        }

        private static int CmdDisconnect()
        {
            if (_project != null)
            {
                var closeMethod = _project.GetType().GetMethod("Close");
                closeMethod.Invoke(_project, null);
                _project = null;
            }
            _tiaPortalInstance = null;
            Console.WriteLine("Disconnected.");
            return 0;
        }
    }
}
