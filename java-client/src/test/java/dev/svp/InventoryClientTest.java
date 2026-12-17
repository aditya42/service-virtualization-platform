package dev.svp;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

import java.io.IOException;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpTimeoutException;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.mockito.ArgumentCaptor;

class InventoryClientTest {
  private final HttpClient http = mock(HttpClient.class);
  private final InventoryClient inventory =
      new InventoryClient(http, "http://localhost:8000/api/virtual/inventory/");

  private HttpResponse<String> reply(int status, String body) {
    HttpResponse<String> response = mock();
    when(response.statusCode()).thenReturn(status);
    when(response.body()).thenReturn(body);
    return response;
  }

  private HttpResponse<String> send() throws Exception {
    return http.send(any(HttpRequest.class), any(HttpResponse.BodyHandler.class));
  }

  @Test
  void followsDepletionWithOneSession() throws Exception {
    var five = reply(200, "{\"sku\":\"SKU-100\",\"available\":true,\"quantity\":5}");
    var four = reply(200, "{\"sku\":\"SKU-100\",\"available\":true,\"quantity\":4}");
    var empty = reply(200, "{\"sku\":\"SKU-100\",\"available\":false,\"quantity\":0}");
    when(send()).thenReturn(five).thenReturn(four).thenReturn(empty);
    for (int expected : new int[] {5, 4, 0}) {
      assertEquals(expected, inventory.quantity("SKU-100", "cart-7"));
    }
    var captor = ArgumentCaptor.forClass(HttpRequest.class);
    verify(http, times(3)).send(captor.capture(), any());
    for (var request : captor.getAllValues()) {
      assertEquals("GET", request.method());
      assertEquals("/api/virtual/inventory/stock/SKU-100", request.uri().getPath());
      assertEquals("cart-7", request.headers().firstValue("X-SVP-Session").orElseThrow());
    }
  }

  @ParameterizedTest
  @ValueSource(
      strings = {
        "{}",
        "{\"sku\":\"OTHER\",\"available\":true,\"quantity\":1}",
        "{\"sku\":\"SKU-100\",\"available\":true,\"quantity\":\"1\"}",
        "{\"sku\":\"SKU-100\",\"available\":true,\"quantity\":0}",
        "{\"sku\":\"SKU-100\",\"available\":false,\"quantity\":-2}"
      })
  void rejectsContractDrift(String body) throws Exception {
    var invalid = reply(200, body);
    when(send()).thenReturn(invalid);
    assertThrows(IOException.class, () -> inventory.quantity("SKU-100", "one"));
  }

  @ParameterizedTest
  @ValueSource(ints = {404, 503, 504})
  void distinguishesFailureFromZeroStock(int status) throws Exception {
    var error = reply(status, "{}");
    when(send()).thenReturn(error);
    var problem = assertThrows(IOException.class, () -> inventory.quantity("SKU-100", "one"));
    assertTrue(problem.getMessage().contains(String.valueOf(status)));
  }

  @Test
  void timeoutDoesNotConsumeASecondStep() throws Exception {
    when(send()).thenThrow(new HttpTimeoutException("timed out"));
    assertThrows(HttpTimeoutException.class, () -> inventory.quantity("SKU-100", "one"));
    verify(http, times(1)).send(any(), any());
  }
}
