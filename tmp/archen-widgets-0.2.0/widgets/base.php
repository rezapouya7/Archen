<?php
defined( 'ABSPATH' ) || exit;

use Elementor\Controls_Manager as CM;
use Elementor\Repeater;

abstract class AW_Base extends \Elementor\Widget_Base {
	public function get_categories() { return [ 'archen' ]; }
	public function get_style_depends(): array { return [ 'aw-front' ]; }
	public function get_script_depends(): array { return [ 'aw-front' ]; }
	public function get_icon() { return 'eicon-star-o'; }
	protected function is_dynamic_content(): bool { return true; }

	protected function sec( string $label = 'محتوا', string $id = 'sec_content' ) {
		$this->start_controls_section( $id, [ 'label' => $label, 'tab' => CM::TAB_CONTENT ] );
	}
	protected function txt( string $id, string $label, $default = '', string $type = 'text', array $extra = [] ) {
		$map = [ 'text' => CM::TEXT, 'area' => CM::TEXTAREA, 'num' => CM::NUMBER, 'url' => CM::URL, 'media' => CM::MEDIA, 'switch' => CM::SWITCHER ];
		$args = [ 'label' => $label, 'type' => $map[ $type ], 'default' => $default, 'label_block' => in_array( $type, [ 'text', 'area', 'url' ], true ) ];
		if ( 'area' === $type ) { $args['rows'] = 3; }
		if ( 'switch' === $type ) { $args['return_value'] = 'yes'; }
		$this->add_control( $id, array_merge( $args, $extra ) );
	}
	protected function rep( string $id, string $label, Repeater $r, array $default, string $title ) {
		$this->add_control( $id, [ 'label' => $label, 'type' => CM::REPEATER, 'fields' => $r->get_controls(), 'default' => $default, 'title_field' => $title ] );
	}
	/** anchor + section heading controls */
	protected function head_controls( string $anchor, string $tag, string $title, string $sub = '', bool $btn = false, string $btn_text = '', string $btn_url = '' ) {
		$this->txt( 'anchor', 'شناسه‌ی بخش (برای لینک #)', $anchor );
		$this->txt( 'tag', 'برچسب', $tag );
		$this->txt( 'title', 'عنوان (برای رنگی کردن: <em>کلمه</em>)', $title, 'area' );
		if ( '' !== $sub ) { $this->txt( 'sub', 'زیرعنوان', $sub, 'area' ); }
		if ( $btn ) {
			$this->txt( 'btn_text', 'متن دکمه', $btn_text );
			$this->txt( 'btn_link', 'لینک دکمه', [ 'url' => $btn_url ], 'url' );
		}
	}
	protected function head( array $s, bool $rv = true ) {
		echo '<div class="sh' . ( $rv ? ' rv' : '' ) . '"><div>';
		if ( ! empty( $s['tag'] ) ) { echo '<span class="tag">' . esc_html( $s['tag'] ) . '</span>'; }
		if ( ! empty( $s['title'] ) ) { echo '<h2>' . aw_kses( $s['title'] ) . '</h2>'; } // phpcs:ignore
		if ( ! empty( $s['sub'] ) ) { echo '<p class="sub">' . esc_html( $s['sub'] ) . '</p>'; }
		echo '</div>';
		if ( ! empty( $s['btn_text'] ) ) { echo '<a class="btn ghost sm" ' . aw_link_attrs( $s['btn_link'] ?? [] ) . '>' . esc_html( $s['btn_text'] ) . '</a>'; } // phpcs:ignore
		echo '</div>';
	}
	protected function anchor( array $s ): string {
		return ! empty( $s['anchor'] ) ? ' id="' . esc_attr( $s['anchor'] ) . '"' : '';
	}
	protected function wa_icon(): string {
		return '<svg viewBox="0 0 24 24" fill="#fff" aria-hidden="true"><path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm0 18.2a8.2 8.2 0 0 1-4.2-1.2l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8s-.4-.1-.6.1-.7.8-.8 1-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.2-.4.2-.4.7-1.3a.5.5 0 0 0 0-.5l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.7 11.8 11.8 0 0 0 4.5 4c1.7.7 2.3.8 3.2.6a2.7 2.7 0 0 0 1.8-1.2 2.2 2.2 0 0 0 .2-1.3c-.1-.1-.3-.2-.5-.3z"/></svg>';
	}
}

/** Current product, or a sample one while editing a template in Elementor. */
function aw_current_product() {
	global $product;
	if ( $product instanceof WC_Product ) { return $product; }
	$p = function_exists( 'wc_get_product' ) ? wc_get_product( get_the_ID() ) : null;
	if ( $p ) { return $p; }
	$ids = function_exists( 'wc_get_products' ) ? wc_get_products( [ 'type' => 'variable', 'limit' => 1, 'status' => 'publish', 'return' => 'ids' ] ) : [];
	return $ids ? wc_get_product( $ids[0] ) : null;
}
