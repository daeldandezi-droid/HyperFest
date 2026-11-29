$(call inherit-product, device/samsung/y2s/lineage_y2s.mk)

PRODUCT_NAME := hyperfest_y2s
PRODUCT_BRAND := samsung
PRODUCT_DEVICE := y2s
PRODUCT_MODEL := SM-G986B
PRODUCT_MANUFACTURER := samsung

PRODUCT_COPY_FILES += \
    vendor/hyperfest/media/bootanimation.zip:system/media/bootanimation.zip

PRODUCT_PACKAGE_OVERLAYS += \
    vendor/hyperfest/overlay
