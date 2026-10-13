"""Error handling example for clearskies."""

import textwrap


def example_error_handling() -> str:
    """Complete example of error handling in clearskies."""
    return textwrap.dedent("""\
        # Example: Error Handling Patterns

        This example demonstrates comprehensive error handling in clearskies applications.

        ## Complete Application with Error Handling

        ```python
        import clearskies
        from clearskies import columns
        from clearskies import configs
        from clearskies.validators import MinimumLength, Required, Unique
        import logging

        logger = logging.getLogger(__name__)

        # Custom validator: subclass clearskies.Validator and implement check().
        # check() returns an error message, or an empty string when the value is valid.
        class PositiveNumber(clearskies.Validator):
            message = configs.String(default="")

            def __init__(self, message: str = ""):
                self.message = message
                self.finalize_and_validate_configuration()

            def check(self, model, column_name: str, data: dict) -> str:
                # Leave missing values to the Required validator
                if data.get(column_name) is None:
                    return ""
                if data[column_name] > 0:
                    return ""
                return self.message or f"'{column_name}' must be a positive number."

        class Product(clearskies.Model):
            id_column_name = "id"
            backend = clearskies.backends.MemoryBackend()

            id = columns.Uuid()
            name = columns.String(validators=[Required(), MinimumLength(3)])
            sku = columns.String(validators=[Required(), Unique()])
            price = columns.Float(validators=[Required(), PositiveNumber("Price must be greater than zero")])
            stock = columns.Integer(validators=[PositiveNumber()])
            category = columns.Select(["electronics", "clothing", "food", "other"])
            created_at = columns.Created()
            updated_at = columns.Updated()

        # Custom error for business logic
        class InsufficientStockError(Exception):
            def __init__(self, product_id: str, requested: int, available: int):
                self.product_id = product_id
                self.requested = requested
                self.available = available
                super().__init__(f"Insufficient stock for product {product_id}")

        class ExternalServiceError(Exception):
            pass

        def charge_payment(product, quantity: int) -> None:
            pass  # call the payment provider; raise ExternalServiceError on failure

        def process_order(products: Product, request_data: dict):
            product_id = request_data.get("product_id")
            quantity = request_data.get("quantity", 0)

            # Input validation: InputErrors -> "input_errors" response,
            # with the endpoint's input_errors_status_code (400 below)
            errors = {}
            if not product_id:
                errors["product_id"] = "Product ID is required"
            if not isinstance(quantity, int) or quantity <= 0:
                errors["quantity"] = "Quantity must be a positive number"
            if errors:
                raise clearskies.exceptions.InputErrors(errors)

            # 404 via the matching exception
            product = products.find(f"id={product_id}")
            if not product:
                raise clearskies.exceptions.NotFound(f"Product {product_id} not found")

            try:
                if product.stock < quantity:
                    raise InsufficientStockError(product_id, quantity, product.stock)
                charge_payment(product, quantity)
            except InsufficientStockError as e:
                logger.warning(f"Insufficient stock: {e}")
                # No exception maps to 409: return a CallableResponse instead
                return clearskies.endpoints.CallableResponse(
                    {"error": f"Insufficient stock. Requested: {e.requested}, Available: {e.available}"},
                    status_code=409,
                )
            except ExternalServiceError as e:
                logger.error(f"External service error: {e}")
                return clearskies.endpoints.CallableResponse(
                    {"error": "Payment service temporarily unavailable. Please try again."},
                    status_code=503,
                    headers={"retry-after": "30"},
                )

            new_stock = product.stock - quantity
            product.save({"stock": new_stock})

            # Any other exception is not caught by clearskies and propagates to the server (500)
            return {
                "order_id": "ord_" + product_id[:8],
                "product_id": product_id,
                "quantity": quantity,
                "total": product.price * quantity,
                "remaining_stock": new_stock,
            }

        wsgi = clearskies.contexts.WsgiRef(
            clearskies.EndpointGroup(
                endpoints=[
                    clearskies.endpoints.RestfulApi(
                        url="products",
                        model_class=Product,
                        readable_column_names=["id", "name", "sku", "price", "stock", "category", "created_at"],
                        writeable_column_names=["name", "sku", "price", "stock", "category"],
                        sortable_column_names=["name", "price", "stock", "created_at"],
                        searchable_column_names=["name", "sku", "category"],
                        default_sort_column_name="name",
                    ),
                    clearskies.endpoints.Callable(
                        process_order,
                        url="orders",
                        request_methods=["POST"],
                        status_code=201,
                        input_errors_status_code=400,
                    ),
                ],
            ),
            classes=[Product],
        )

        if __name__ == "__main__":
            wsgi()
        ```

        ## Usage Examples

        ### Successful Operations

        ```bash
        # Create a product
        $ curl 'http://localhost:8080/products' \\
            -d '{"name": "Widget", "sku": "WDG-001", "price": 29.99, "stock": 100, "category": "electronics"}' | jq
        {
            "status": "success",
            "data": {
                "id": "abc123...",
                "name": "Widget",
                "sku": "WDG-001",
                "price": 29.99,
                "stock": 100,
                "category": "electronics"
            }
        }

        # Place an order (HTTP 201)
        $ curl 'http://localhost:8080/orders' \\
            -d '{"product_id": "abc123...", "quantity": 5}' | jq
        {
            "status": "success",
            "data": {
                "order_id": "ord_abc123",
                "product_id": "abc123...",
                "quantity": 5,
                "total": 149.95,
                "remaining_stock": 95
            }
        }
        ```

        ### Validation Errors

        ```bash
        # Missing required fields
        $ curl 'http://localhost:8080/products' \\
            -d '{"name": "AB"}' | jq
        {
            "status": "input_errors",
            "error": "",
            "data": [],
            "pagination": {},
            "input_errors": {
                "name": "'name' must be at least 3 characters long.",
                "sku": "Sku is required",
                "price": "Price is required"
            }
        }

        # Invalid price
        $ curl 'http://localhost:8080/products' \\
            -d '{"name": "Widget", "sku": "WDG-002", "price": -10}' | jq
        {
            "status": "input_errors",
            "error": "",
            "data": [],
            "pagination": {},
            "input_errors": {
                "price": "Price must be greater than zero"
            }
        }

        # Duplicate SKU
        $ curl 'http://localhost:8080/products' \\
            -d '{"name": "Another Widget", "sku": "WDG-001", "price": 19.99}' | jq
        {
            "status": "input_errors",
            "error": "",
            "data": [],
            "pagination": {},
            "input_errors": {
                "sku": "Sku must be unique"
            }
        }
        ```

        ### Business Logic Errors

        ```bash
        # Missing quantity (HTTP 400, from input_errors_status_code=400)
        $ curl 'http://localhost:8080/orders' -d '{"product_id": "abc123..."}' | jq
        {
            "status": "input_errors",
            "error": "",
            "data": [],
            "pagination": {},
            "input_errors": {"quantity": "Quantity must be a positive number"}
        }

        # Product not found (HTTP 404)
        $ curl 'http://localhost:8080/orders' \\
            -d '{"product_id": "nonexistent", "quantity": 5}' | jq
        {
            "status": "client_error",
            "error": "Product nonexistent not found",
            "data": [],
            "pagination": {},
            "input_errors": {}
        }

        # Insufficient stock (HTTP 409). CallableResponse data is still wrapped
        # in the standard response, so the error details live in "data".
        $ curl 'http://localhost:8080/orders' \\
            -d '{"product_id": "abc123...", "quantity": 1000}' | jq
        {
            "status": "success",
            "error": "",
            "data": {"error": "Insufficient stock. Requested: 1000, Available: 95"},
            "pagination": {},
            "input_errors": {}
        }

        # Payment service down (HTTP 503, Retry-After: 30)
        {
            "status": "success",
            "error": "",
            "data": {"error": "Payment service temporarily unavailable. Please try again."},
            "pagination": {},
            "input_errors": {}
        }
        ```
    """)
