using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Web.Script.Serialization;

internal static class Worker
{
    public static int Main(string[] args)
    {
        if (args.Length != 2 || args[0] != "--dotpikouf-plugin")
            return 2;

        var json = new JavaScriptSerializer();
        try
        {
            var request = json.Deserialize<Dictionary<string, object>>(File.ReadAllText(args[1]));
            if (!Equals(request["api_version"], "1.0") || !Equals(request["action"], "effect"))
                throw new InvalidOperationException("This worker only implements effect requests for API 1.0.");

            using (var image = new Bitmap((string)request["input"]))
            {
                image.RotateFlip(RotateFlipType.RotateNoneFlipX);
                image.Save((string)request["output"], ImageFormat.Png);
            }
            File.WriteAllText("response.json", "{\"api_version\":\"1.0\",\"status\":\"ok\"}");
            return 0;
        }
        catch (Exception error)
        {
            File.WriteAllText("response.json", json.Serialize(new {
                api_version = "1.0",
                status = "error",
                message = error.Message
            }));
            return 0;
        }
    }
}
