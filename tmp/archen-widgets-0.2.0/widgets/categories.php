<?php
defined( 'ABSPATH' ) || exit;
use Elementor\Repeater;
use Elementor\Controls_Manager as CM;

class AW_Categories extends AW_Base {
	public function get_name() { return 'aw-categories'; }
	public function get_title() { return 'آرچن: مجموعه‌ها'; }
	public function get_icon() { return 'eicon-gallery-grid'; }

	protected function register_controls() {
		$this->sec();
		$this->head_controls( 'collections', 'مجموعه‌ها', 'برای هر <em>فضا</em>، یک انتخاب', '', true, 'همه‌ی محصولات', '/shop/' );
		$r = new Repeater();
		$r->add_control( 'title', [ 'label' => 'عنوان', 'type' => CM::TEXT, 'default' => '' ] );
		$r->add_control( 'sub', [ 'label' => 'توضیح', 'type' => CM::TEXT, 'default' => '' ] );
		$r->add_control( 'image', [ 'label' => 'تصویر', 'type' => CM::MEDIA ] );
		$r->add_control( 'link', [ 'label' => 'لینک', 'type' => CM::URL, 'default' => [ 'url' => '/shop/' ] ] );
		$this->rep( 'items', 'مجموعه‌ها (اولی بزرگ نمایش داده می‌شود)', $r, [
			[ 'title' => 'مبل ال', 'sub' => 'برای پذیرایی‌های بزرگ' ],
			[ 'title' => 'راحتی', 'sub' => 'دو و سه‌نفره' ],
			[ 'title' => 'تک‌نفره', 'sub' => 'گوشه‌ی دنج خانه' ],
			[ 'title' => 'ناهارخوری', 'sub' => 'چهار، شش و هشت‌نفره' ],
			[ 'title' => 'سرویس خواب', 'sub' => 'تاج پارچه‌ای' ],
		], '{{{ title }}}' );
		$this->end_controls_section();
	}
	protected function render() {
		$s = $this->get_settings_for_display();
		echo '<div class="aw"><section' . $this->anchor( $s ) . '><div class="in">'; // phpcs:ignore
		$this->head( $s );
		echo '<div class="cats">';
		foreach ( (array) $s['items'] as $it ) {
			echo '<a class="rv z" ' . aw_link_attrs( $it['link'] ?? [] ) . '><div class="ph">' . aw_img( $it['image'] ?? [], $it['title'], 'loading="lazy"' ) . '</div><div class="lbl"><div><b>' . esc_html( $it['title'] ) . '</b><small>' . esc_html( $it['sub'] ) . '</small></div><span class="go">←</span></div></a>'; // phpcs:ignore
		}
		echo '</div></div></section></div>';
	}
}
