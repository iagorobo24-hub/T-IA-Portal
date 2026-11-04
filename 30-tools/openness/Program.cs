using System;
using System.IO;
using System.Linq;
using System.Reflection;

internal static class Program
{
    public static int Main()
    {
        try
        {
            Api.Global.Openness().Initialize(tiaMajorVersion: 20);
            Console.WriteLine("resolverInitialized=true");
            
            var asm = typeof(TiaPortal).Assembly;
            Console.WriteLine($"engineeringAssembly={asm.FullName}");
            
            Console.WriteLine("\n=== Buscando clases relevantes ===");
            var types = asm.GetTypes()
                .Where(t => t.Name.Contains("PlcSoftware") || 
                           t.Name.Contains("PlcTag") || 
                           t.Name.Contains("TagTable") || 
                           t.Name.Contains("InstanceDb") ||
                           t.Name.Contains("InstanceDB") ||
                           t.Name.Contains("FunctionBlock") ||
                           t.Name.Contains("PlcBlock") ||
                           t.Name.Contains("BlockGroup") ||
                           t.Name.Contains("PlcType") ||
                           t.Name.Contains("UserDataType"))
                .OrderBy(t => t.FullName)
                .ToList();

            foreach (var t in types)
            {
                Console.WriteLine($"  {t.FullName}");
            }

            Console.WriteLine("\n=== Buscando métodos CreateInstanceDB, CreateTag, DeleteTag ===");
            foreach (var t in types)
            {
                foreach (var m in t.GetMethods())
                {
                    if (m.Name.Contains("CreateInstance") || 
                        m.Name.Contains("CreateTag") || 
                        m.Name.Contains("DeleteTag") ||
                        m.Name.Contains("CreateBlock") ||
                        m.Name.Contains("CreateInstance"))
                    {
                        Console.WriteLine($"  {t.FullName}.{m.Name}(");
                        foreach (var p in m.GetParameters())
                        {
                            var pType = p.ParameterType;
                            var tName = pType.IsGenericType ? pType.GetGenericTypeDefinition().FullName : pType.FullName;
                            Console.WriteLine($"      {tName} {p.Name}");
                        }
                        Console.WriteLine($"    ) -> {m.ReturnType.FullName}");
                    }
                }
            }

            Console.WriteLine("\n=== Buscando propiedades TagTableComposition, BlockGroup, Blocks ===");
            foreach (var t in types)
            {
                foreach (var p in t.GetProperties())
                {
                    if (p.Name.Contains("TagTable") || p.Name.Contains("BlockGroup") || p.Name.Contains("Blocks") || p.Name.Contains("DeviceItems") || p.Name.Contains("PlcSoftware"))
                    {
                        Console.WriteLine($"  {t.FullName}.{p.Name} : {p.PropertyType.FullName}");
                    }
                }
            }

            Console.WriteLine("\n=== Buscando clases TagTable, PlcTag, InstanceDb, UserDataType ===");
            foreach (var t in asm.GetTypes())
            {
                if (t.Name.Contains("TagTable") || t.Name.Contains("PlcTag") || t.Name.Contains("InstanceDb") || t.Name.Contains("UserDataType"))
                {
                    Console.WriteLine($"  {t.FullName}");
                }
            }

            Console.WriteLine("\nreadOnlyApiProbe=true");
            return 0;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine(ex.GetType().FullName + ": " + ex.Message);
            if (ex.InnerException != null)
            {
                Console.Error.WriteLine("inner=" + ex.InnerException.GetType().FullName + ": " + ex.InnerException.Message);
            }
            return 1;
        }
    }
}
