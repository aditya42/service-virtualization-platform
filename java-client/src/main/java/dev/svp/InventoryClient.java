package dev.svp;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;

/** A consumer of either the virtual inventory endpoint or an exported WireMock revision. */
public final class InventoryClient {
  private final HttpClient http;
  private final String base;
  private static final ObjectMapper JSON = new ObjectMapper();

  public InventoryClient(HttpClient http, String base) {
    this.http = http;
    this.base = base.replaceFirst("/+$", "");
  }

  public int quantity(String sku, String session) throws IOException, InterruptedException {
    if (!sku.matches("[A-Za-z0-9_-]+")) throw new IllegalArgumentException("Invalid SKU");
    var request =
        HttpRequest.newBuilder(URI.create(base + "/stock/" + sku))
            .timeout(Duration.ofSeconds(3))
            .header("X-SVP-Session", session)
            .GET()
            .build();
    var response = http.send(request, HttpResponse.BodyHandlers.ofString());
    if (response.statusCode() != 200)
      throw new IOException("Inventory HTTP " + response.statusCode());
    var body = JSON.readTree(response.body());
    var quantity = body.path("quantity");
    if (!sku.equals(body.path("sku").textValue())
        || !quantity.isIntegralNumber()
        || !quantity.canConvertToInt()
        || quantity.intValue() < 0
        || !body.path("available").isBoolean()
        || body.path("available").booleanValue() != (quantity.intValue() > 0)) {
      throw new IOException("Inconsistent inventory response");
    }
    return quantity.intValue();
  }
}
