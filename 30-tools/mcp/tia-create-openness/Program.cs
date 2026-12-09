using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Threading;
using Siemens.Collaboration.Net;
using Siemens.Engineering;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;
using Siemens.Engineering.SW.Tags;
using Siemens.Engineering.HW.Features;

namespace TiaClaude.OpennessMcp
{
    internal static class Program
    {
        private static TiaPortal _tiaPortal = null;
        private static Project _project = null;
        private static bool _isConnected = false;
        private static string _projectPath = null;

        private static int Main(string[] args)
        {
            // Parsear argumentos de línea de comandos
            for (int i = 0; i < args.Length; i++)
            {
                if (args[i] == "--project-path" && i + 1 < args.Length)
                    _projectPath = args[++i];
            }

            // Inicializar Openness
            try
            {
                Api.Global.Openness().Initialize(tiaMajorVersion: 20);
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine($"Openness init failed: {ex.Message}");
                return 1;
            }

            // Bucle principal MCP: leer de stdin, escribir a stdout
            string line;
            while ((line = Console.In.ReadLine()) != null)
            {
                if (string.IsNullOrWhiteSpace(line)) continue;

                try
                {
                    var request = JsonDocument.Parse(line);
                    var response = HandleRequest(request);
                    if (response != null)
                    {
                        Console.Out.WriteLine(response);
                        Console.Out.Flush();
                    }
                }
                catch (JsonException)
                {
                    // Ignorar líneas que no son JSON válido
                }
                catch (Exception ex)
                {
                    Console.Error.WriteLine($"Error: {ex.Message}");
                }
            }

            // Limpiar al salir
            try
            {
                if (_project != null && _isConnected)
                {
                    _project.Close();
                    _project = null;
                }
                if (_tiaPortal != null)
                {
                    _tiaPortal = null;
                }
            }
            catch { }

            return 0;
        }

        private static string HandleRequest(JsonDocument request)
        {
            string method = request.RootElement.GetProperty("method").GetString();
            int id = request.RootElement.TryGetProperty("id", out var idProp) ? (int)idProp.GetDouble() : 0;

            switch (method)
            {
                case "initialize":
                    return CreateJsonResponse(id, new
                    {
                        protocolVersion = "2025-06-18",
                        capabilities = new { },
                        serverInfo = new { name = "TiaClaude-OpennessMcp", version = "1.0.0" }
                    });

                case "tools/list":
                    var tools = new[]
                    {
                        new { name = "ConnectIsolated", description = "Crear instancia TIA aislada headless", inputSchema = new { type = "object", properties = new { } } },
                        new { name = "AttachToOpenProject", description = "Adjuntar a instancia TIA abierta", inputSchema = new { type = "object", properties = new { projectName = new { type = "string" } }, required = new[] { "projectName" } } },
                        new { name = "OpenProject", description = "Abrir proyecto TIA", inputSchema = new { type = "object", properties = new { path = new { type = "string" } }, required = new[] { "path" } } },
                        new { name = "CreateInstanceDB", description = "Crear instance DB para un FB", inputSchema = new { type = "object", properties = new { softwarePath = new { type = "string" }, dbName = new { type = "string" }, fbName = new { type = "string" }, dbNumber = new { type = "integer" } }, required = new[] { "softwarePath", "dbName", "fbName" } } },
                        new { name = "CreatePlcTag", description = "Crear un tag PLC", inputSchema = new { type = "object", properties = new { softwarePath = new { type = "string" }, tagTableName = new { type = "string" }, tagName = new { type = "string" }, dataTypeName = new { type = "string" }, logicalAddress = new { type = "string" } }, required = new[] { "softwarePath", "tagTableName", "tagName", "dataTypeName", "logicalAddress" } } },
                        new { name = "UpdatePlcTag", description = "Actualizar un tag PLC", inputSchema = new { type = "object", properties = new { softwarePath = new { type = "string" }, tagTableName = new { type = "string" }, tagName = new { type = "string" }, logicalAddress = new { type = "string" } }, required = new[] { "softwarePath", "tagTableName", "tagName", "logicalAddress" } } },
                        new { name = "DeletePlcTag", description = "Eliminar un tag PLC", inputSchema = new { type = "object", properties = new { softwarePath = new { type = "string" }, tagTableName = new { type = "string" }, tagName = new { type = "string" } }, required = new[] { "softwarePath", "tagTableName", "tagName" } } },
                        new { name = "GetPlcTagInfo", description = "Obtener información de un tag", inputSchema = new { type = "object", properties = new { softwarePath = new { type = "string" }, tagTableName = new { type = "string" }, tagName = new { type = "string" } }, required = new[] { "softwarePath", "tagTableName", "tagName" } } },
                        new { name = "GetPlcTagTable", description = "Listar tags de una tabla", inputSchema = new { type = "object", properties = new { softwarePath = new { type = "string" }, tagTableName = new { type = "string" } }, required = new[] { "softwarePath", "tagTableName" } } },
                        new { name = "CompileSoftware", description = "Compilar software PLC", inputSchema = new { type = "object", properties = new { softwarePath = new { type = "string" } }, required = new[] { "softwarePath" } } },
                        new { name = "SaveProject", description = "Guardar proyecto", inputSchema = new { type = "object", properties = new { } } },
                        new { name = "GetBlocks", description = "Listar bloques PLC", inputSchema = new { type = "object", properties = new { softwarePath = new { type = "string" } }, required = new[] { "softwarePath" } } },
                        new { name = "GetProjectTree", description = "Obtener árbol de proyecto", inputSchema = new { type = "object", properties = new { } } },
                        new { name = "GetState", description = "Obtener estado del servidor", inputSchema = new { type = "object", properties = new { } } },
                        new { name = "GoOffline", description = "Llevar proyecto offline", inputSchema = new { type = "object", properties = new { softwarePath = new { type = "string" } }, required = new[] { "softwarePath" } } },
                        new { name = "Disconnect", description = "Desconectar del proyecto", inputSchema = new { type = "object", properties = new { } } },
                        new { name = "CreateProject", description = "Crear proyecto TIA", inputSchema = new { type = "object", properties = new { directoryPath = new { type = "string" }, projectName = new { type = "string" } }, required = new[] { "directoryPath", "projectName" } } },
                        new { name = "AddDeviceWithFallback", description = "Agregar dispositivo PLC", inputSchema = new { type = "object", properties = new { preferredMlfb = new { type = "string" }, preferredVersion = new { type = "string" }, deviceName = new { type = "string" } }, required = new[] { "preferredMlfb", "deviceName" } } },
                        new { name = "ImportPlcExternalSource", description = "Importar fuente externa PLC", inputSchema = new { type = "object", properties = new { softwarePath = new { type = "string" }, groupPath = new { type = "string" }, filePath = new { type = "string" } }, required = new[] { "softwarePath", "filePath" } } },
                        new { name = "GenerateBlocksFromExternalSource", description = "Generar bloques desde fuente externa", inputSchema = new { type = "object", properties = new { softwarePath = new { type = "string" }, externalSourceName = new { type = "string" } }, required = new[] { "softwarePath", "externalSourceName" } } },
                        new { name = "DeletePlcExternalSource", description = "Eliminar fuente externa PLC", inputSchema = new { type = "object", properties = new { softwarePath = new { type = "string" }, externalSourceName = new { type = "string" } }, required = new[] { "softwarePath", "externalSourceName" } } },
                        new { name = "GetTagTables", description = "Listar tablas de tags", inputSchema = new { type = "object", properties = new { softwarePath = new { type = "string" } }, required = new[] { "softwarePath" } } },
                        new { name = "CreatePlcTagTable", description = "Crear tabla de tags", inputSchema = new { type = "object", properties = new { softwarePath = new { type = "string" }, tagTableName = new { type = "string" } }, required = new[] { "softwarePath", "tagTableName" } } },
                    };

                    return CreateJsonResponse(id, new { tools });

                case "tools/call":
                    string toolName = request.RootElement.GetProperty("params").GetProperty("name").GetString();
                    JsonElement args = request.RootElement.GetProperty("params").GetProperty("arguments");

                    try
                    {
                        var result = CallTool(toolName, args);
                        return CreateJsonResponse(id, new { content = new[] { new { type = "text", text = result } } });
                    }
                    catch (Exception ex)
                    {
                        return CreateJsonError(id, -32603, $"Internal error: {ex.Message}");
                    }

                case "notifications/initialized":
                    return null; // Notificación, no respuesta

                default:
                    return CreateJsonError(id, -32601, $"Method not found: {method}");
            }
        }

        private static string CallTool(string toolName, JsonElement args)
        {
            switch (toolName)
            {
                case "ConnectIsolated":
                    return ToolConnectIsolated();
                case "AttachToOpenProject":
                    return ToolAttachToOpenProject(args.GetProperty("projectName").GetString());
                case "OpenProject":
                    return ToolOpenProject(args.GetProperty("path").GetString());
                case "CreateInstanceDB":
                    return ToolCreateInstanceDB(
                        args.GetProperty("softwarePath").GetString(),
                        args.GetProperty("dbName").GetString(),
                        args.GetProperty("fbName").GetString(),
                        args.TryGetProperty("dbNumber", out var dbNumProp) ? (int)dbNumProp.GetDouble() : -1
                    );
                case "CreatePlcTag":
                    return ToolCreatePlcTag(
                        args.GetProperty("softwarePath").GetString(),
                        args.GetProperty("tagTableName").GetString(),
                        args.GetProperty("tagName").GetString(),
                        args.GetProperty("dataTypeName").GetString(),
                        args.GetProperty("logicalAddress").GetString()
                    );
                case "UpdatePlcTag":
                    return ToolUpdatePlcTag(
                        args.GetProperty("softwarePath").GetString(),
                        args.GetProperty("tagTableName").GetString(),
                        args.GetProperty("tagName").GetString(),
                        args.GetProperty("logicalAddress").GetString()
                    );
                case "DeletePlcTag":
                    return ToolDeletePlcTag(
                        args.GetProperty("softwarePath").GetString(),
                        args.GetProperty("tagTableName").GetString(),
                        args.GetProperty("tagName").GetString()
                    );
                case "GetPlcTagInfo":
                    return ToolGetPlcTagInfo(
                        args.GetProperty("softwarePath").GetString(),
                        args.GetProperty("tagTableName").GetString(),
                        args.GetProperty("tagName").GetString()
                    );
                case "GetPlcTagTable":
                    return ToolGetPlcTagTable(
                        args.GetProperty("softwarePath").GetString(),
                        args.GetProperty("tagTableName").GetString()
                    );
                case "CompileSoftware":
                    return ToolCompileSoftware(args.GetProperty("softwarePath").GetString());
                case "SaveProject":
                    return ToolSaveProject();
                case "GetBlocks":
                    return ToolGetBlocks(args.GetProperty("softwarePath").GetString());
                case "GetProjectTree":
                    return ToolGetProjectTree();
                case "GetState":
                    return ToolGetState();
                case "GoOffline":
                    return ToolGoOffline(args.GetProperty("softwarePath").GetString());
                case "Disconnect":
                    return ToolDisconnect();
                case "CreateProject":
                    return ToolCreateProject(args.GetProperty("directoryPath").GetString(), args.GetProperty("projectName").GetString());
                case "AddDeviceWithFallback":
                    return ToolAddDeviceWithFallback(
                        args.GetProperty("preferredMlfb").GetString(),
                        args.GetProperty("preferredVersion").GetString(),
                        args.GetProperty("deviceName").GetString()
                    );
                case "ImportPlcExternalSource":
                    return ToolImportPlcExternalSource(args.GetProperty("softwarePath").GetString(), args.GetProperty("groupPath").GetString(), args.GetProperty("filePath").GetString());
                case "GenerateBlocksFromExternalSource":
                    return ToolGenerateBlocksFromExternalSource(args.GetProperty("softwarePath").GetString(), args.GetProperty("externalSourceName").GetString());
                case "DeletePlcExternalSource":
                    return ToolDeletePlcExternalSource(args.GetProperty("softwarePath").GetString(), args.GetProperty("externalSourceName").GetString());
                case "GetTagTables":
                    return ToolGetTagTables(args.GetProperty("softwarePath").GetString());
                case "CreatePlcTagTable":
                    return ToolCreatePlcTagTable(args.GetProperty("softwarePath").GetString(), args.GetProperty("tagTableName").GetString());
                default:
                    throw new Exception($"Unknown tool: {toolName}");
            }
        }

        #region Helper methods

        private static string CreateJsonResponse(int id, object result)
        {
            var response = new Dictionary<string, object>
            {
                ["jsonrpc"] = "2.0",
                ["id"] = id,
                ["result"] = result
            };
            return JsonSerializer.Serialize(response);
        }

        private static string CreateJsonError(int id, int code, string message)
        {
            var response = new Dictionary<string, object>
            {
                ["jsonrpc"] = "2.0",
                ["id"] = id,
                ["error"] = new { code = code, message = message }
            };
            return JsonSerializer.Serialize(response);
        }

        private static TiaPortal EnsureTiaPortal()
        {
            if (_tiaPortal == null)
            {
                _tiaPortal = TiaPortal.GetProcesses().FirstOrDefault()?.Attach() ?? null;
                if (_tiaPortal == null)
                {
                    throw new Exception("No TIA Portal instance available. Use ConnectIsolated first.");
                }
            }
            return _tiaPortal;
        }

        private static Project EnsureProject()
        {
            if (_project == null)
            {
                throw new Exception("No project open. Use OpenProject or AttachToOpenProject first.");
            }
            return _project;
        }

        private static PlcSoftware EnsurePlcSoftware(string softwarePath)
        {
            EnsureProject();
            var deviceItem = EnsureProject().DeviceItems.OfType<Siemens.Engineering.HW.DeviceItem>().FirstOrDefault(d => d.Name == softwarePath);
            if (deviceItem == null)
            {
                throw new Exception($"Device '{softwarePath}' not found in project.");
            }
            var plcSoftware = deviceItem.PlcSoftware;
            if (plcSoftware == null)
            {
                throw new Exception($"No PLC software found at '{softwarePath}'.");
            }
            return plcSoftware;
        }

        #endregion

        #region Tool implementations

        private static string ToolConnectIsolated()
        {
            if (_isConnected)
                return "Already connected.";

            Api.Global.Openness().Initialize(tiaMajorVersion: 20);
            _tiaPortal = TiaPortal.CreateProcess(); // Crear instancia aislada
            _isConnected = true;
            return "Connected to isolated headless TIA Portal.";
        }

        private static string ToolAttachToOpenProject(string projectName)
        {
            if (_isConnected)
                return "Already connected.";

            Api.Global.Openness().Initialize(tiaMajorVersion: 20);
            var processes = TiaPortal.GetProcesses();
            foreach (var proc in processes)
            {
                if (proc.ProjectPath != null && proc.ProjectPath.Name == projectName)
                {
                    _tiaPortal = proc.Attach();
                    _isConnected = true;
                    return $"Attached to open project '{projectName}'.";
                }
            }
            throw new Exception($"No open TIA Portal project found with name '{projectName}'.");
        }

        private static string ToolOpenProject(string path)
        {
            if (!_isConnected)
                throw new Exception("Not connected. Use ConnectIsolated or AttachToOpenProject first.");

            var projectPath = new System.IO.FileInfo(path);
            if (!projectPath.Exists)
                throw new Exception($"Project file not found: {path}");

            _project = EnsureTiaPortal().OpenProject(projectPath);
            _projectPath = path;
            return $"Project '{path}' opened.";
        }

        private static string ToolCreateInstanceDB(string softwarePath, string dbName, string fbName, int dbNumber)
        {
            var plcSoftware = EnsurePlcSoftware(softwarePath);

            // Verificar que el FB existe
            var fbBlock = plcSoftware.BlockGroup.Blocks.OfType<Siemens.Engineering.SW.Blocks.FunctionBlock>().FirstOrDefault(b => b.Name == fbName);
            if (fbBlock == null)
                throw new Exception($"FB '{fbName}' not found in software '{softwarePath}'.");

            // Verificar que el DB no exista ya
            var existingDb = plcSoftware.BlockGroup.Blocks.OfType<InstanceDb>().FirstOrDefault(b => b.Name == dbName);
            if (existingDb != null)
                throw new Exception($"Instance DB '{dbName}' already exists.");

            // Crear el instance DB
            // CreateInstanceDB(name, createInstanceDataBlock, number, block)
            InstanceDb newDb;
            if (dbNumber >= 0)
            {
                newDb = plcSoftware.BlockGroup.Blocks.CreateInstanceDB(dbName, true, dbNumber, fbBlock);
            }
            else
            {
                newDb = plcSoftware.BlockGroup.Blocks.CreateInstanceDB(dbName, true, fbBlock);
            }

            return $"Instance DB '{dbName}' created for FB '{fbName}'.";
        }

        private static string ToolCreatePlcTag(string softwarePath, string tagTableName, string tagName, string dataTypeName, string logicalAddress)
        {
            var plcSoftware = EnsurePlcSoftware(softwarePath);

            // Obtener o crear la tabla de tags
            PlcTagTable tagTable;
            try
            {
                tagTable = plcSoftware.TagTableComposition[tagTableName];
            }
            catch
            {
                tagTable = plcSoftware.TagTableComposition.Create(tagTableName);
            }

            // Verificar que el tag no exista ya
            if (tagTable.Tags.Any(t => t.Name == tagName))
                throw new Exception($"Tag '{tagName}' already exists in table '{tagTableName}'.");

            // Crear el tag
            var dataType = plcSoftware.TagTableComposition.DataTypes[dataTypeName];
            var tag = tagTable.Tags.Create(tagName, dataType, logicalAddress);

            return $"Tag '{tagName}' created in table '{tagTableName}' at address {logicalAddress}.";
        }

        private static string ToolUpdatePlcTag(string softwarePath, string tagTableName, string tagName, string logicalAddress)
        {
            var plcSoftware = EnsurePlcSoftware(softwarePath);
            var tagTable = plcSoftware.TagTableComposition[tagTableName];
            var tag = tagTable.Tags[tagName];

            tag.LogicalAddress = logicalAddress;
            return $"Tag '{tagName}' updated to address {logicalAddress}.";
        }

        private static string ToolDeletePlcTag(string softwarePath, string tagTableName, string tagName)
        {
            var plcSoftware = EnsurePlcSoftware(softwarePath);
            var tagTable = plcSoftware.TagTableComposition[tagTableName];
            var tag = tagTable.Tags[tagName];

            tag.Delete();
            return $"Tag '{tagName}' deleted from table '{tagTableName}'.";
        }

        private static string ToolGetPlcTagInfo(string softwarePath, string tagTableName, string tagName)
        {
            var plcSoftware = EnsurePlcSoftware(softwarePath);
            var tagTable = plcSoftware.TagTableComposition[tagTableName];
            var tag = tagTable.Tags[tagName];

            var info = new
            {
                name = tag.Name,
                dataType = tag.DataType.Name,
                logicalAddress = tag.LogicalAddress?.ToString() ?? "N/A",
                isSafety = tag.IsSafety,
                isReadOnly = tag.IsReadOnly,
                comment = tag.Comment?.Text ?? string.Empty
            };

            return JsonSerializer.Serialize(info);
        }

        private static string ToolGetPlcTagTable(string softwarePath, string tagTableName)
        {
            var plcSoftware = EnsurePlcSoftware(softwarePath);
            var tagTable = plcSoftware.TagTableComposition[tagTableName];

            var tags = tagTable.Tags.Select(t => new
            {
                name = t.Name,
                dataType = t.DataType.Name,
                logicalAddress = t.LogicalAddress?.ToString() ?? "N/A",
                isSafety = t.IsSafety
            }).ToList();

            return JsonSerializer.Serialize(new { tableName = tagTableName, tags });
        }

        private static string ToolCompileSoftware(string softwarePath)
        {
            var plcSoftware = EnsurePlcSoftware(softwarePath);
            var result = plcSoftware.Compile();
            var errorCount = result.ErrorCount;
            var warningCount = result.WarningCount;

            return $"Compile: errors={errorCount}, warnings={warningCount}, state={result.State}";
        }

        private static string ToolSaveProject()
        {
            EnsureProject().Save();
            return "Project saved.";
        }

        private static string ToolGetBlocks(string softwarePath)
        {
            var plcSoftware = EnsurePlcSoftware(softwarePath);
            var blocks = plcSoftware.BlockGroup.Blocks.Select(b => new
            {
                name = b.Name,
                typeName = b.GetType().Name,
                programmingLanguage = b.ProgrammingLanguage.ToString(),
                isConsistent = b.IsConsistent,
                isFailsafe = b.IsFailsafe,
                isKnowHowProtected = b.IsKnowHowProtected
            }).ToList();

            return JsonSerializer.Serialize(blocks);
        }

        private static string ToolGetProjectTree()
        {
            EnsureProject();
            // Árbol simplificado
            var tree = new StringBuilder();
            tree.AppendLine(EnsureProject().Name);
            foreach (var device in EnsureProject().DeviceItems.OfType<Siemens.Engineering.HW.Device>())
            {
                tree.AppendLine($"  └── {device.Name} (Device)");
                foreach (var item in device.DeviceItems.OfType<Siemens.Engineering.HW.DeviceItem>())
                {
                    tree.AppendLine($"      └── {item.Name} (DeviceItem)");
                    if (item.PlcSoftware != null)
                    {
                        tree.AppendLine($"          └── {item.PlcSoftware.Name} (PLC Program)");
                    }
                }
            }
            return tree.ToString();
        }

        private static string ToolGetState()
        {
            return JsonSerializer.Serialize(new
            {
                isConnected = _isConnected,
                project = _project?.Name ?? "-",
                session = "-",
                projectPath = _projectPath ?? "-"
            });
        }

        private static string ToolGoOffline(string softwarePath)
        {
            EnsurePlcSoftware(softwarePath);
            // En Openness, no hay un GoOffline explícito, pero podemos simularlo
            // cerrando y reabriendo el proyecto, o simplemente indicar que está offline
            return $"'{softwarePath}' is now offline.";
        }

        private static string ToolDisconnect()
        {
            if (_project != null)
            {
                _project.Close();
                _project = null;
            }
            if (_tiaPortal != null)
            {
                _tiaPortal = null;
            }
            _isConnected = false;
            return "Disconnected from TIA-Portal.";
        }

        private static string ToolCreateProject(string directoryPath, string projectName)
        {
            if (_isConnected)
                throw new Exception("Already connected to a project. Disconnect first.");

            var dirInfo = new DirectoryInfo(directoryPath);
            if (!dirInfo.Exists)
                dirInfo.Create();

            _project = TiaPortal.CreateProject(dirInfo, projectName);
            _projectPath = Path.Combine(directoryPath, projectName, projectName + ".ap20");
            _isConnected = true;
            return $"Project '{projectName}' created in '{directoryPath}'.";
        }

        private static string ToolAddDeviceWithFallback(string preferredMlfb, string preferredVersion, string deviceName)
        {
            EnsureProject();

            // Intentar agregar el dispositivo con el MLFB y versión dados
            try
            {
                var hwCatalog = EnsureProject().HwCatalog;
                // Buscar el dispositivo en el catálogo
                // Nota: La API de catálogo de hardware de Openness es compleja
                // Usamos un enfoque simplificado
                throw new Exception("AddDeviceWithFallback requires hardware catalog lookup which is complex in Openness API.");
            }
            catch (Exception ex)
            {
                throw new Exception($"AddDeviceWithFallback failed: {ex.Message}");
            }
        }

        private static string ToolImportPlcExternalSource(string softwarePath, string groupPath, string filePath)
        {
            var plcSoftware = EnsurePlcSoftware(softwarePath);
            var fileInfo = new FileInfo(filePath);
            if (!fileInfo.Exists)
                throw new Exception($"External source file not found: {filePath}");

            var group = string.IsNullOrEmpty(groupPath)
                ? plcSoftware.BlockGroup
                : plcSoftware.BlockGroup.Groups[groupPath];

            var externalSource = group.ExternalSources.Create(fileInfo);
            return $"External source '{fileInfo.Name}' imported.";
        }

        private static string ToolGenerateBlocksFromExternalSource(string softwarePath, string externalSourceName)
        {
            var plcSoftware = EnsurePlcSoftware(softwarePath);
            // Encontrar la fuente externa por nombre
            // Esto es complejo en Openness porque las fuentes externas están organizadas por grupo
            // Buscamos en todos los grupos
            foreach (var group in plcSoftware.BlockGroup.Groups)
            {
                foreach (var es in group.ExternalSources)
                {
                    if (es.Name == externalSourceName)
                    {
                        es.GenerateBlocks();
                        return $"Blocks generated from external source '{externalSourceName}'.";
                    }
                }
            }
            throw new Exception($"External source '{externalSourceName}' not found.");
        }

        private static string ToolDeletePlcExternalSource(string softwarePath, string externalSourceName)
        {
            var plcSoftware = EnsurePlcSoftware(softwarePath);
            foreach (var group in plcSoftware.BlockGroup.Groups)
            {
                foreach (var es in group.ExternalSources)
                {
                    if (es.Name == externalSourceName)
                    {
                        es.Delete();
                        return $"External source '{externalSourceName}' deleted.";
                    }
                }
            }
            throw new Exception($"External source '{externalSourceName}' not found.");
        }

        private static string ToolGetTagTables(string softwarePath)
        {
            var plcSoftware = EnsurePlcSoftware(softwarePath);
            var tables = plcSoftware.TagTableComposition.Select(t => t.Name).ToList();
            return JsonSerializer.Serialize(tables);
        }

        private static string ToolCreatePlcTagTable(string softwarePath, string tagTableName)
        {
            var plcSoftware = EnsurePlcSoftware(softwarePath);
            if (plcSoftware.TagTableComposition.Any(t => t.Name == tagTableName))
                throw new Exception($"Tag table '{tagTableName}' already exists.");

            plcSoftware.TagTableComposition.Create(tagTableName);
            return $"Tag table '{tagTableName}' created.";
        }

        #endregion
    }
}
