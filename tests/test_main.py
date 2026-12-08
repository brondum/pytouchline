import logging
import xml.etree.ElementTree as ET
from ssl import VerifyMode
from unittest.mock import AsyncMock, patch, MagicMock

import httpx
import pytest

from pytouchline_extended import (
    Parameter,
    PyTouchline,
    TouchlineConnectionError,
    TouchlineError,
    TouchlineHTTPError,
    TouchlineResponseError,
    TouchlineTimeoutError,
)


def test_init():
    touchline = PyTouchline(id=1, url="http://192.168.1.254")
    assert touchline._id == 1
    assert touchline._url == "http://192.168.1.254"
    assert touchline._timeout == 10.0
    assert touchline._temp_scale == 100
    assert touchline._read_path == "/cgi-bin/ILRReadValues.cgi"
    assert touchline._write_path == "/cgi-bin/writeVal.cgi"


def test_init_defaults():
    touchline = PyTouchline()
    assert touchline._id == 0
    assert touchline._url == ""
    assert touchline._timeout == 10.0


def test_init_custom_timeout():
    touchline = PyTouchline(id=0, url="http://192.168.1.254", timeout=30.0)
    assert touchline._timeout == 30.0


def test_get_touchline_request():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")
    items = ["<i><n>test</n></i>"]
    request = touchline._get_touchline_request(items)

    assert "<body>" in request
    assert "<version>1.0</version>" in request
    assert "<client>IMaster6_02_00</client>" in request
    assert "<client_ver>6.02.0006</client_ver>" in request
    assert "<file_name>room</file_name>" in request
    assert "<item_list>" in request
    assert "<i><n>test</n></i>" in request
    assert "</item_list>" in request
    assert "</body>" in request


def test_get_touchline_device_item():
    touchline = PyTouchline(id=5, url="http://192.168.1.254")
    items = touchline._get_touchline_device_item(5)

    assert len(items) == 1
    assert items[0].startswith("<i>")
    assert items[0].endswith("</i>")
    assert "<n>G5.name</n>" in items[0]
    assert "<n>G5.SollTempMaxVal</n>" in items[0]
    assert "<n>G5.SollTempMinVal</n>" in items[0]
    assert "<n>G5.WeekProg</n>" in items[0]
    assert "<n>G5.OPMode</n>" in items[0]
    assert "<n>G5.SollTemp</n>" in items[0]
    assert "<n>G5.RaumTemp</n>" in items[0]
    assert "<n>G5.kurzID</n>" in items[0]
    assert "<n>G5.ownerKurzID</n>" in items[0]
    assert "CD.upass" not in items[0]


def test_parse_number_of_devices():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")
    xml_response = ET.fromstring("""
        <body>
            <item_list>
                <i>
                    <n>totalNumberOfDevices</n>
                    <v>5</v>
                </i>
            </item_list>
        </body>
    """)

    result = touchline._parse_number_of_devices(xml_response)
    assert result == "5"


def test_parse_device():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")
    xml_response = ET.fromstring("""
        <body>
            <item_list>
                <i>
                    <n>G0.name</n>
                    <v>Living Room</v>
                    <n>G0.SollTempMaxVal</n>
                    <v>3000</v>
                    <n>G0.SollTempMinVal</n>
                    <v>500</v>
                    <n>G0.WeekProg</n>
                    <v>0</v>
                    <n>G0.OPMode</n>
                    <v>1</v>
                    <n>G0.SollTemp</n>
                    <v>2200</v>
                    <n>G0.RaumTemp</n>
                    <v>2150</v>
                    <n>G0.kurzID</n>
                    <v>1</v>
                    <n>G0.ownerKurzID</n>
                    <v>100</v>
                </i>
            </item_list>
        </body>
    """)

    touchline._parse_device(xml_response)
    assert touchline._parameter["Name"] == "Living Room"
    assert touchline._parameter["Temperature"] == "2150"
    assert touchline._parameter["Setpoint"] == "2200"
    assert touchline._parameter["Device ID"] == "1"
    assert touchline._parameter["Controller ID"] == "100"


def test_get_name():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    # Test when name doesn't exist
    assert touchline.get_name() is None

    # Test when name exists
    touchline._parameter["Name"] = "Kitchen"
    assert touchline.get_name() == "Kitchen"


def test_get_current_temperature():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    # Test when temperature doesn't exist
    assert touchline.get_current_temperature() is None

    # Test when temperature exists (2150 = 21.50°C)
    touchline._parameter["Temperature"] = "2150"
    assert touchline.get_current_temperature() == 21.5


def test_get_target_temperature():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    # Test when setpoint doesn't exist
    assert touchline.get_target_temperature() is None

    # Test when setpoint exists (2200 = 22.00°C)
    touchline._parameter["Setpoint"] = "2200"
    assert touchline.get_target_temperature() == 22.0


def test_get_target_temperature_high():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    assert touchline.get_target_temperature_high() is None

    touchline._parameter["Setpoint max"] = "3000"
    assert touchline.get_target_temperature_high() == 30.0


def test_get_target_temperature_low():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    assert touchline.get_target_temperature_low() is None

    touchline._parameter["Setpoint min"] = "500"
    assert touchline.get_target_temperature_low() == 5.0


def test_get_week_program():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    assert touchline.get_week_program() is None

    touchline._parameter["Week program"] = "2"
    assert touchline.get_week_program() == 2


def test_get_operation_mode():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    assert touchline.get_operation_mode() is None

    touchline._parameter["Operation mode"] = "1"
    assert touchline.get_operation_mode() == 1


def test_get_device_id():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    assert touchline.get_device_id() is None

    touchline._parameter["Device ID"] = "5"
    assert touchline.get_device_id() == 5


def test_get_controller_id():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    assert touchline.get_controller_id() is None

    touchline._parameter["Controller ID"] = "10"
    assert touchline.get_controller_id() == 10


def test_parameter_class():
    param = Parameter(name="test_name", desc="Test Description", type=Parameter.G)

    assert param.get_name() == "test_name"
    assert param.get_desc() == "Test Description"
    assert param.get_type() == Parameter.G
    assert param.get_type() == 1


def test_parameter_types():
    assert Parameter.CD == 0
    assert Parameter.G == 1
    assert Parameter.R == 2


@pytest.mark.asyncio
async def test_get_number_of_devices_async_success():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    mock_response = ET.fromstring("""
        <body>
            <item_list>
                <i>
                    <n>totalNumberOfDevices</n>
                    <v>3</v>
                </i>
            </item_list>
        </body>
    """)

    with patch.object(touchline, '_request_and_receive_xml', new_callable=AsyncMock) as mock_request:
        mock_request.return_value = mock_response
        result = await touchline.get_number_of_devices_async()
        assert result == 3


@pytest.mark.asyncio
async def test_get_number_of_devices_async_failure():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    # Simulate a response where parsing fails (AttributeError from None)
    mock_response = ET.fromstring("""
        <body>
            <item_list>
            </item_list>
        </body>
    """)

    with patch.object(touchline, '_request_and_receive_xml', new_callable=AsyncMock) as mock_request:
        mock_request.return_value = mock_response
        with pytest.raises(TouchlineResponseError, match="Could not fetch the number of devices"):
            await touchline.get_number_of_devices_async()


@pytest.mark.asyncio
async def test_get_hostname_async():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    mock_response = ET.fromstring("""
        <body>
            <item_list>
                <i>
                    <n>hw.HostName</n>
                    <v>TouchlineController</v>
                </i>
            </item_list>
        </body>
    """)

    with patch.object(touchline, '_request_and_receive_xml', new_callable=AsyncMock) as mock_request:
        mock_request.return_value = mock_response
        result = await touchline.get_hostname_async()
        assert result == "TouchlineController"


@pytest.mark.asyncio
async def test_update_async():
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    mock_response = ET.fromstring("""
        <body>
            <item_list>
                <i>
                    <n>G0.name</n>
                    <v>Bedroom</v>
                    <n>G0.SollTempMaxVal</n>
                    <v>3000</v>
                    <n>G0.SollTempMinVal</n>
                    <v>500</v>
                    <n>G0.WeekProg</n>
                    <v>0</v>
                    <n>G0.OPMode</n>
                    <v>1</v>
                    <n>G0.SollTemp</n>
                    <v>2100</v>
                    <n>G0.RaumTemp</n>
                    <v>2050</v>
                    <n>G0.kurzID</n>
                    <v>2</v>
                    <n>G0.ownerKurzID</n>
                    <v>100</v>
                </i>
            </item_list>
        </body>
    """)

    with patch.object(touchline, '_request_and_receive_xml', new_callable=AsyncMock) as mock_request:
        mock_request.return_value = mock_response
        await touchline.update_async()

        assert touchline.get_name() == "Bedroom"
        assert touchline.get_current_temperature() == 20.5
        assert touchline.get_target_temperature() == 21.0


@pytest.mark.asyncio
async def test_request_and_receive_xml_empty_response():
    """Test that empty responses are handled gracefully"""
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    mock_response = MagicMock()
    mock_response.is_success = True
    mock_response.content = b""  # Empty response

    with patch('httpx.AsyncClient') as mock_client:
        mock_client.return_value.__aenter__.return_value.request = AsyncMock(return_value=mock_response)

        with pytest.raises(TouchlineResponseError, match="Touchline controller returned empty response"):
            await touchline._request_and_receive_xml("<test/>")


@pytest.mark.asyncio
async def test_request_and_receive_xml_invalid_xml():
    """Test that invalid XML responses are handled gracefully"""
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    mock_response = MagicMock()
    mock_response.is_success = True
    mock_response.content = b"This is not XML"

    with patch('httpx.AsyncClient') as mock_client:
        mock_client.return_value.__aenter__.return_value.request = AsyncMock(return_value=mock_response)

        with pytest.raises(TouchlineResponseError, match="Invalid XML response from Touchline controller"):
            await touchline._request_and_receive_xml("<test/>")


@pytest.mark.asyncio
async def test_request_and_receive_xml_timeout():
    """Test that timeout exceptions are handled gracefully"""
    import httpx
    touchline = PyTouchline(id=0, url="http://192.168.1.254", timeout=5.0)

    with patch('httpx.AsyncClient') as mock_client:
        mock_client.return_value.__aenter__.return_value.request = AsyncMock(
            side_effect=httpx.TimeoutException("Connection timeout")
        )

        with pytest.raises(TouchlineTimeoutError, match="Touchline controller timeout after 5.0 seconds"):
            await touchline._request_and_receive_xml("<test/>")


@pytest.mark.asyncio
async def test_request_and_receive_xml_network_error():
    """Test that network errors are handled gracefully"""
    import httpx
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    with patch('httpx.AsyncClient') as mock_client:
        mock_client.return_value.__aenter__.return_value.request = AsyncMock(
            side_effect=httpx.ConnectError("Connection refused")
        )

        with pytest.raises(TouchlineConnectionError, match="Network error connecting to Touchline controller"):
            await touchline._request_and_receive_xml("<test/>")


@pytest.mark.asyncio
async def test_get_async_client():
    """Test get_async_client returns a correctly configured httpx.AsyncClient"""
    import httpx
    timeout = 15.0
    touchline = PyTouchline(id=0, url="http://192.168.1.254", timeout=timeout)

    client = touchline.get_async_client()

    assert isinstance(client, httpx.AsyncClient)
    assert client.timeout.connect == timeout
    assert client.timeout.read == timeout
    assert client.timeout.write == timeout
    assert client.timeout.pool == timeout
    # verify=False in httpx is handled by the transport
    assert client._transport._pool._ssl_context.check_hostname is False
    assert client._transport._pool._ssl_context.verify_mode is VerifyMode.CERT_NONE

    await client.aclose()


def test_exception_hierarchy():
    assert issubclass(TouchlineError, Exception)
    assert issubclass(TouchlineConnectionError, TouchlineError)
    assert issubclass(TouchlineTimeoutError, TouchlineConnectionError)
    assert issubclass(TouchlineHTTPError, TouchlineError)
    assert not issubclass(TouchlineHTTPError, TouchlineConnectionError)
    assert issubclass(TouchlineResponseError, TouchlineError)


@pytest.mark.asyncio
async def test_request_and_receive_xml_http_error():
    """Test that non-success HTTP status codes raise TouchlineHTTPError with the status code"""
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    mock_response = MagicMock()
    mock_response.is_success = False
    mock_response.status_code = 500
    mock_response.text = "Internal Server Error"

    with patch('httpx.AsyncClient') as mock_client:
        mock_client.return_value.__aenter__.return_value.request = AsyncMock(return_value=mock_response)

        with pytest.raises(TouchlineHTTPError, match=r"did not respond successfully \(HTTP 500\)") as exc_info:
            await touchline._request_and_receive_xml("<test/>")

    assert exc_info.value.status_code == 500


@pytest.mark.asyncio
async def test_update_async_unparseable_device():
    """Test that a response missing device data raises TouchlineResponseError"""
    touchline = PyTouchline(id=3, url="http://192.168.1.254")

    mock_response = ET.fromstring("<body></body>")

    with patch.object(touchline, '_request_and_receive_xml', new_callable=AsyncMock) as mock_request:
        mock_request.return_value = mock_response
        with pytest.raises(TouchlineResponseError, match="Could not parse device 3"):
            await touchline.update_async()


@pytest.mark.asyncio
async def test_write_parameter_async_network_error():
    """Test that network errors while writing are wrapped"""
    import httpx
    touchline = PyTouchline(id=0, url="http://192.168.1.254")
    touchline._parameter["Unique ID"] = "0"

    with patch('httpx.AsyncClient') as mock_client:
        mock_client.return_value.__aenter__.return_value.request = AsyncMock(
            side_effect=httpx.ConnectError("Connection refused")
        )

        with pytest.raises(TouchlineConnectionError, match="Network error connecting to Touchline controller"):
            await touchline.write_parameter_async("SollTemp", 2200)


@pytest.mark.asyncio
async def test_write_parameter_async_http_error():
    """Test that non-success HTTP status codes while writing raise TouchlineHTTPError"""
    touchline = PyTouchline(id=0, url="http://192.168.1.254")
    touchline._parameter["Unique ID"] = "0"

    mock_response = MagicMock()
    mock_response.is_success = False
    mock_response.status_code = 500
    mock_response.text = "Internal Server Error"

    with patch('httpx.AsyncClient') as mock_client:
        mock_client.return_value.__aenter__.return_value.request = AsyncMock(return_value=mock_response)

        with pytest.raises(TouchlineHTTPError, match=r"Failed to write parameter SollTemp.*\(HTTP 500\)") as exc_info:
            await touchline.write_parameter_async("SollTemp", 2200)

    assert exc_info.value.status_code == 500


@pytest.mark.asyncio
async def test_injected_client_is_used_and_not_closed():
    """Test that a client passed to the constructor is used for requests and left open"""
    import httpx
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, content=b"<body><item_list><i><n>totalNumberOfDevices</n><v>4</v></i></item_list></body>")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        touchline = PyTouchline(id=0, url="http://192.168.1.254", timeout=7.0, client=client)

        with patch.object(touchline, 'get_async_client') as mock_get_async_client:
            assert await touchline.get_number_of_devices_async() == 4
            mock_get_async_client.assert_not_called()

        assert not client.is_closed

    assert len(requests) == 1
    assert str(requests[0].url) == "http://192.168.1.254/cgi-bin/ILRReadValues.cgi"
    assert requests[0].extensions["timeout"] == {"connect": 7.0, "read": 7.0, "write": 7.0, "pool": 7.0}



@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("side_effect", "content", "expected"),
    [
        pytest.param(httpx.ConnectError("Connection refused"), None, TouchlineConnectionError, id="network_error"),
        pytest.param(httpx.TimeoutException("timeout"), None, TouchlineTimeoutError, id="timeout"),
        pytest.param(None, b"", TouchlineResponseError, id="empty_response"),
        pytest.param(None, b"<body>CD.upass secret", TouchlineResponseError, id="invalid_xml"),
    ],
)
async def test_errors_are_raised_not_logged(
    caplog: pytest.LogCaptureFixture,
    side_effect: Exception | None,
    content: bytes | None,
    expected: type[TouchlineError],
):
    """Test that the library leaves logging of errors to the caller and never logs response bodies"""
    caplog.set_level(logging.DEBUG, logger="pytouchline_extended")
    touchline = PyTouchline(id=0, url="http://192.168.1.254")

    mock_response = MagicMock()
    mock_response.is_success = True
    mock_response.content = content

    with patch('httpx.AsyncClient') as mock_client:
        mock_client.return_value.__aenter__.return_value.request = AsyncMock(
            side_effect=side_effect, return_value=mock_response
        )
        with pytest.raises(expected) as exc_info:
            await touchline._request_and_receive_xml("<test/>")

    assert not [record for record in caplog.records if record.levelno > logging.DEBUG]
    assert "secret" not in caplog.text
    assert "secret" not in str(exc_info.value)


def test_py_typed_marker_exists():
    """Test that PEP 561 py.typed marker is shipped in the package"""
    from pathlib import Path
    import pytouchline_extended

    py_typed = Path(pytouchline_extended.__file__).resolve().parent / "py.typed"
    assert py_typed.is_file()


def test_parse_device_empty_xml_values_return_none():
    """Test that empty <v/> tags ('None') and 'NA' placeholders return None from getters"""
    touchline = PyTouchline(id=3, url="http://192.168.1.254")
    xml_response = ET.fromstring("""
        <body>
            <item_list>
                <i>
                    <n>G3.name</n>
                    <v>wineroom</v>
                    <n>G3.SollTempMaxVal</n>
                    <v/>
                    <n>G3.SollTempMinVal</n>
                    <v></v>
                    <n>G3.WeekProg</n>
                    <v/>
                    <n>G3.OPMode</n>
                    <v>0</v>
                    <n>G3.SollTemp</n>
                    <v>1850</v>
                    <n>G3.RaumTemp</n>
                    <v>1839</v>
                    <n>G3.kurzID</n>
                    <v>4</v>
                    <n>G3.ownerKurzID</n>
                    <v>109</v>
                </i>
            </item_list>
        </body>
    """)

    touchline._parse_device(xml_response)
    assert touchline.get_name() == "wineroom"
    assert touchline.get_week_program() is None
    assert touchline.get_target_temperature_high() is None
    assert touchline.get_target_temperature_low() is None
    assert touchline.get_operation_mode() == 0
    assert touchline.get_target_temperature() == 18.5
    assert touchline.get_current_temperature() == 18.39

    touchline._parameter["Name"] = "NA"
    touchline._parameter["Temperature"] = "NA"
    assert touchline.get_name() is None
    assert touchline.get_current_temperature() is None


def test_invalid_integer_parameter_raises_response_error():
    """Test that corrupted non-numeric values raise TouchlineResponseError"""
    touchline = PyTouchline(id=3, url="http://192.168.1.254")
    touchline._parameter["Week program"] = "corrupted"

    with pytest.raises(TouchlineResponseError, match="Invalid integer value for Week program on device 3"):
        touchline.get_week_program()


def test_parse_device_key_based_omitted_reordered_and_orphan_values():
    """Test key-based parsing when tags are reordered, omitted, or have orphan <v/> tags"""
    touchline = PyTouchline(id=2, url="http://192.168.1.254")
    xml_response = ET.fromstring("""
        <body>
            <item_list>
                <i>
                    <v></v>
                    <n>G2.RaumTemp</n><v>2267</v>
                    <v/>
                    <n>R0.SystemStatus</n><v>0</v>
                    <n>G2.SollTemp</n><v>2200</v>
                    <n>G2.DanglingWithoutValue</n>
                    <n>G2.WeekProg</n><v>NA</v>
                </i>
                <i>
                    <n>G2.kurzID</n><v>7</v>
                    <n>G2.ownerKurzID</n><v>38</v>
                    <n>G2.name</n><v>Office</v>
                </i>
            </item_list>
        </body>
    """)

    touchline._parse_device(xml_response)
    assert touchline._parameter["Unique ID"] == "2"
    assert touchline.get_name() == "Office"
    assert touchline.get_current_temperature() == 22.67
    assert touchline.get_target_temperature() == 22.0
    assert touchline.get_device_id() == 7
    assert touchline.get_controller_id() == 38
    assert touchline.get_week_program() is None
    assert touchline.get_operation_mode() is None
    assert touchline.get_target_temperature_high() is None
    assert touchline.get_target_temperature_low() is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "xml_body",
    [
        "<body><item_list></item_list></body>",
        "<body><item_list><i></i></item_list></body>",
        "<body><item_list><i><v/><v></v></i></item_list></body>",
    ],
)
async def test_update_async_missing_room_tags_raises_response_error(xml_body: str):
    """Test that empty <item_list> or orphan-only <i> blocks raise TouchlineResponseError"""
    touchline = PyTouchline(id=9, url="http://192.168.1.254")
    mock_response = ET.fromstring(xml_body)

    with patch.object(touchline, "_request_and_receive_xml", new_callable=AsyncMock) as mock_request:
        mock_request.return_value = mock_response
        with pytest.raises(TouchlineResponseError, match="Could not parse device 9"):
            await touchline.update_async()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("raw_name", "expected_name"),
    [
        pytest.param("Børneværelse".encode("utf-8"), "Børneværelse", id="utf8"),
        pytest.param("Børneværelse".encode("cp1252"), "Børneværelse", id="cp1252_danish"),
        pytest.param("Küche".encode("cp1252"), "Küche", id="cp1252_german_umlaut"),
        pytest.param("Büro €".encode("cp1252"), "Büro €", id="cp1252_euro"),
        pytest.param(b"Room\x81", "Room\ufffd", id="cp1252_undefined_byte"),
    ],
)
async def test_request_and_receive_xml_decodes_latin1_room_name(
    raw_name: bytes, expected_name: str
):
    """Test that UTF-8 and Windows-1252 / Latin-1 room names are decoded cleanly"""
    raw_xml = (
        b"<body><item_list><i>"
        b"<n>G0.name</n><v>" + raw_name + b"</v>"
        b"<n>G0.RaumTemp</n><v>2125</v>"
        b"</i></item_list></body>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert "CD.upass" not in request.content.decode("utf-8")
        return httpx.Response(200, content=raw_xml)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        touchline = PyTouchline(id=0, url="http://192.168.1.254", client=client)
        await touchline.update_async()

    assert touchline.get_name() == expected_name
    assert touchline.get_current_temperature() == 21.25


@pytest.mark.asyncio
async def test_generic_parameter_writes_room_and_controller():
    """Test generic parameter writes for both G<n>.* and R0.* paths and URL encoding"""
    urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        urls.append(str(request.url))
        query = request.url.raw_path.decode("ascii").split("?", 1)[1]
        _, raw_val = query.split("=", 1)
        from urllib.parse import unquote
        return httpx.Response(200, content=unquote(raw_val).encode("utf-8"))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        touchline = PyTouchline(id=2, url="http://192.168.1.254", client=client)

        # Works before update_async() using self._id fallback
        assert await touchline.set_name_async("Living Room") is True
        # Controller-level full key write via shared transport helper
        raw_controller = await touchline._write_raw_parameter_async("R0.OPModeRegler", 1)
        assert raw_controller == b"1"

    assert urls == [
        "http://192.168.1.254/cgi-bin/writeVal.cgi?G2.name=Living%20Room",
        "http://192.168.1.254/cgi-bin/writeVal.cgi?R0.OPModeRegler=1",
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("target_temp", "echo_body", "expected_query", "expected_ok"),
    [
        pytest.param(22.5, b"2250", "G0.SollTemp=2250", True, id="int_echo"),
        pytest.param(22.5, b"2250.0\r\n", "G0.SollTemp=2250", True, id="float_newline_echo"),
        pytest.param(19.9, b"1990", "G0.SollTemp=1990", True, id="float_rounding"),
        pytest.param(22.5, b"2100", "G0.SollTemp=2250", False, id="mismatched_echo"),
        pytest.param(22.5, b"", "G0.SollTemp=2250", False, id="empty_echo"),
    ],
)
async def test_set_temperature_integer_scaling_and_numeric_echo(
    target_temp: float,
    echo_body: bytes,
    expected_query: str,
    expected_ok: bool,
):
    """Test integer hundredths scaling and numeric echo validation on writes"""
    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        return httpx.Response(200, content=echo_body)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        touchline = PyTouchline(id=0, url="http://192.168.1.254", client=client)
        assert await touchline.set_target_temperature_async(target_temp) is expected_ok

    assert seen_urls == [f"http://192.168.1.254/cgi-bin/writeVal.cgi?{expected_query}"]
